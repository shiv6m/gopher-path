"""Crawl the public UMN Twin Cities catalog (all colleges).

Step 1  list_course_urls()  - walk the /courses listing in a real browser
                              (it's a client-rendered app) and collect every
                              /courses/<id> link. ~14k courses.
Step 2  fetch_courses()     - download each course page, cache the HTML in
                              data/raw/, and parse it with parse_course_page.

Be polite: robots.txt allows crawling, but we still go slowly (default 1
request/second) and cache everything so re-runs only fetch new pages.

Usage:
    python -m gopher_path.scraper.crawl --limit 50          # quick test
    python -m gopher_path.scraper.crawl                     # full catalog
    python -m gopher_path.scraper.crawl --subject CSCI      # one subject
"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
from pathlib import Path

import httpx
from playwright.async_api import async_playwright

from .parse import parse_course_page

BASE = "https://umtc.catalog.prod.coursedog.com"
DATA = Path(__file__).resolve().parents[2] / "data"
RAW = DATA / "raw"
URLS_FILE = DATA / "course_urls.json"
OUT_FILE = DATA / "courses.jsonl"
UA = "GopherPath/0.1 (student project; contact via github.com/shiv6m/gopher-path)"
COURSE_LINK = re.compile(r"/courses/(\d+)$")


async def list_course_urls(subject: str | None = None, max_pages: int | None = None) -> list[str]:
    """Walk the course listing page by page and collect course links."""
    urls: dict[str, str] = {}
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        page = await browser.new_page(user_agent=UA)
        await page.goto(f"{BASE}/courses", wait_until="networkidle")

        if subject:
            box = page.get_by_role("searchbox", name="Search Courses")
            await box.fill(subject)
            await box.press("Enter")
            await page.wait_for_timeout(1500)

        page_no = 0
        while True:
            page_no += 1
            await page.wait_for_selector("a[href*='/courses/']", timeout=20000)
            links = await page.eval_on_selector_all(
                "a[href*='/courses/']",
                "as => as.map(a => [a.href, a.innerText.split('\\n')[0]])",
            )
            before = len(urls)
            for href, label in links:
                if COURSE_LINK.search(href):
                    urls.setdefault(href, label)
            print(f"listing page {page_no}: +{len(urls) - before} (total {len(urls)})")

            if max_pages and page_no >= max_pages:
                break
            nxt = page.get_by_role("button", name=re.compile(r"next", re.I)).or_(
                page.get_by_role("link", name=re.compile(r"next", re.I))
            )
            if await nxt.count() == 0 or await nxt.first.is_disabled():
                break
            first_before = links[0][0] if links else None
            await nxt.first.click()
            # wait until the first result changes, i.e. the next page rendered
            await page.wait_for_function(
                "prev => { const a = document.querySelector(\"a[href*='/courses/']\"); return a && a.href !== prev; }",
                arg=first_before,
                timeout=20000,
            )
            await page.wait_for_timeout(1000)  # politeness
        await browser.close()

    if subject:
        urls = {u: l for u, l in urls.items() if l.upper().startswith(subject.upper())}
    return list(urls)


async def fetch_courses(urls: list[str], delay: float = 1.0) -> list[dict]:
    """Fetch (or read from cache) each course page and parse it."""
    RAW.mkdir(parents=True, exist_ok=True)
    courses: list[dict] = []
    failed: list[str] = []
    async with httpx.AsyncClient(headers={"User-Agent": UA}, timeout=30, follow_redirects=True) as client:
        for i, url in enumerate(urls, 1):
            cid = COURSE_LINK.search(url).group(1)
            cache = RAW / f"{cid}.html"
            if cache.exists():
                html = cache.read_text()
            else:
                r = await client.get(url)
                r.raise_for_status()
                html = r.text
                cache.write_text(html)
                await asyncio.sleep(delay)
            course = parse_course_page(html, url=url)
            if course:
                course["source_id"] = cid
                courses.append(course)
            else:
                failed.append(url)
            if i % 100 == 0:
                print(f"fetched {i}/{len(urls)} ({len(failed)} unparsed)")
    if failed:
        # Server HTML didn't contain the course (page may need JS); re-render those.
        print(f"{len(failed)} pages need a browser render, retrying with Playwright")
        courses += await _render_and_parse(failed)
    return courses


async def _render_and_parse(urls: list[str]) -> list[dict]:
    out = []
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        page = await browser.new_page(user_agent=UA)
        for url in urls:
            await page.goto(url, wait_until="networkidle")
            html = await page.content()
            cid = COURSE_LINK.search(url).group(1)
            (RAW / f"{cid}.html").write_text(html)
            c = parse_course_page(html, url=url)
            if c:
                c["source_id"] = cid
                out.append(c)
            else:
                print(f"could not parse {url}")
            await page.wait_for_timeout(1000)
        await browser.close()
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--subject", help="only one subject, e.g. CSCI")
    ap.add_argument("--limit", type=int, help="stop after this many courses (testing)")
    ap.add_argument("--max-pages", type=int, help="stop the listing walk after N pages")
    ap.add_argument("--delay", type=float, default=1.0, help="seconds between requests")
    ap.add_argument("--refresh-urls", action="store_true", help="re-walk the listing even if cached")
    args = ap.parse_args()

    DATA.mkdir(parents=True, exist_ok=True)
    if URLS_FILE.exists() and not args.refresh_urls and not args.subject:
        urls = json.loads(URLS_FILE.read_text())
        print(f"using {len(urls)} cached course URLs")
    else:
        max_pages = args.max_pages or ((args.limit // 20 + 1) if args.limit else None)
        urls = asyncio.run(list_course_urls(args.subject, max_pages))
        if not args.subject and not args.limit:
            URLS_FILE.write_text(json.dumps(urls))

    if args.limit:
        urls = urls[: args.limit]
    courses = asyncio.run(fetch_courses(urls, delay=args.delay))
    with OUT_FILE.open("w") as f:
        for c in courses:
            f.write(json.dumps(c) + "\n")
    print(f"wrote {len(courses)} courses to {OUT_FILE}")


if __name__ == "__main__":
    main()
