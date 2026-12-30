# Gopher Path

An AI course and degree planner for **every college at UMN Twin Cities**: CSE, CLA, Carlson, CBS, CFANS, CEHD, Design, Nursing, Public Health and the rest.

Ask *"I'm a sophomore in CLA, what should I take next fall to finish my Psych major and a CS minor?"* and get a semester-by-semester plan that respects prerequisites, with a link to the official catalog page for every course.

> Not affiliated with or endorsed by the University of Minnesota. Always confirm plans with your advisor.

## How it works

```
UMN public catalog ──crawl──▶ data/courses.jsonl ──load──▶ Postgres (+ pgvector)
                                                               │
                                        tools.py (search, prereqs, check_plan)
                                       ┌───────────────┼────────────────┐
                                  FastAPI app      MCP server      AI agent (wk 3)
                                  (web UI)      (Claude/ChatGPT)
```

- **Crawler** reads the public Twin Cities catalog (about 14k courses), politely at 1 request/sec, and caches every page.
- **Prereq graph:** prereqs are stored as AND-of-OR groups. Plan checking is deterministic code, never the LLM.
- **One set of tools** (`gopher_path/tools.py`) used by the web API, the MCP server and the agent.

## Quick start

```bash
# 1. Database (Postgres 16 + pgvector)
docker compose up -d

# 2. Backend
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
playwright install chromium

# 3. Crawl: try 50 courses first, then the whole catalog
python -m gopher_path.scraper.crawl --limit 50
python -m gopher_path.scraper.crawl             # ~4 hours at 1 req/s, resumable

# 4. Load into Postgres
python -m gopher_path.db.load
OPENAI_API_KEY=... python -m gopher_path.db.embed   # course embeddings, resumable

# 5. Run the API → http://localhost:8000/docs
uvicorn gopher_path.api.main:app --reload

# Tests
pytest
```

## Use it from Claude (MCP)

Add this to your Claude Desktop config (`claude_desktop_config.json`):

```json
{
  "mcpServers": {
    "gopher-path": {
      "command": "/absolute/path/to/gopher-path/backend/.venv/bin/python",
      "args": ["-m", "gopher_path.mcp_server"],
      "cwd": "/absolute/path/to/gopher-path/backend"
    }
  }
}
```

Tools: `search_courses`, `get_course`, `get_prereqs`, `similar_courses`, `course_unlocks`, `check_plan`.

## API

| Method | Path | What it does |
|---|---|---|
| GET | `/courses/search?q=machine learning&subject=CSCI` | hybrid keyword + vector search |
| GET | `/courses/{code}` | one course |
| GET | `/courses/{code}/prereqs` | prereq groups plus raw catalog text |
| GET | `/courses/{code}/similar` | courses with the closest descriptions (needs embeddings) |
| GET | `/courses/{code}/unlocks` | courses this one is a prereq for |
| POST | `/plans/check` | validate a semester plan |
| POST | `/apas` | upload an APAS PDF: courses taken and requirements left (nothing stored) |

## Data and ethics

- Only public catalog pages. robots.txt allows crawling, and we rate-limit and cache anyway.
- Students never give us their UMN login. Degree audits are uploaded as PDFs (week 5).

See [`docs/PLAN.md`](docs/PLAN.md) for the roadmap.
