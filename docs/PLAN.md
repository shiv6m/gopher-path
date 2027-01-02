# Roadmap

Goal: real users from every Twin Cities college before fall 2027 registration opens.

## Week 1–2: Data ✅ started
- [x] Course page parser (tested on a real catalog page)
- [x] Prereq parser: AND-of-OR groups, subject carry-over ("CSCI 2011 or 2033"), drops "or instructor consent"
- [x] Postgres schema: courses, prereqs, colleges, programs
- [x] Loader, tools, FastAPI, MCP server (tested end to end)
- [ ] Run the full crawl (~14k courses) and spot-check 50 random courses by hand
  - [x] `python -m gopher_path.scraper.report --sample 50` writes the spot-check checklist
- [ ] Measure the prereq parser: % of courses with prereq text that parse into at least one group
  - [x] `python -m gopher_path.scraper.report` prints coverage and unparsed examples; run it after the full crawl
  - [x] Bare leading numbers ("2021 or EE 2361") default to the course's own subject
  - [x] Course levels ("any 3000-level CSCI course") are not parsed as course codes
  - [x] Square brackets group alternatives like parentheses ("[CSCI 2011 or MATH 2283], CSCI 2041")
  - [x] A clause after "; or" is an alternative to everything before it ("A, B; or C")
  - [x] Repeated groups and groups that contain another group are dropped
- [ ] Programs crawler: majors and minors for every college → `programs.requirements`
  - [x] `scraper.programs.parse_program_page()` reads name, kind (major/minor/certificate), college and each requirement's courses and "Take N courses/credits" rule (built on a hand-made sample; check against a real program page)

## Week 3–4: Agent
- [x] Embeddings for course descriptions in pgvector, plus hybrid search (keyword + vector)
  - [x] `python -m gopher_path.db.embed` fills `courses.embedding` (OpenAI `text-embedding-3-small`, resumable)
  - [x] `similar_courses(code)` nearest-neighbor lookup (tools, `/courses/{code}/similar`, MCP)
  - [x] `search_courses` fuses full-text and vector rankings with reciprocal rank fusion
- [x] Chat agent with tool calling over `tools.py`
  - [x] `agent.chat()` tool-calling loop with OpenAI function specs for every tool (model call is injectable)
  - [x] `POST /chat` takes the conversation and returns the new assistant and tool messages
- [x] Model routing: small model for lookups, larger model for planning
  - [x] `agent.pick_model()` sends questions about plans, majors, minors or graduating to `gpt-4o`, the rest to `gpt-4o-mini`
- [x] Every answer cites `catalog_url`
  - [x] `agent.cite_sources()` appends a Sources list for each course the answer mentions whose `catalog_url` came back from a tool
  - [x] `get_prereqs` returns the course's `catalog_url`, so prereq answers are cited too
  - [x] `unlocks` returns each course's title and `catalog_url`, not bare codes
  - [x] `check_plan` problems carry the flagged course's `catalog_url`

## Week 5: Degree audit
- [ ] Upload an APAS PDF → parse completed courses and remaining requirements
  - [x] `apas.parse_courses()` reads course lines (term, code, credits, grade, title); `completed_codes()` skips F/N/W/I and in-progress (built on a hand-made sample; check against a real audit)
  - [x] `apas.remaining_requirements()` lists unmet requirements with courses or credits needed and their SELECT FROM courses
  - [x] `POST /apas` takes the PDF upload and returns courses, `completed`, `in_progress` and remaining requirements
- [x] Never store the PDF; keep only the parsed course list, and only if the user opts in
  - [x] `/apas` reads the PDF in memory and stores nothing
  - [x] `saved_courses` table plus `tools.save_courses()` / `get_saved_courses()` keep only the parsed course list under a random id
  - [x] `POST /apas?save=true` saves the course list and returns `saved_id`; `GET /saved/{id}` reads it back

## Week 6: Web UI (Next.js + Tailwind + shadcn)
- [x] Chat page
  - [x] `frontend/` Next.js + Tailwind app; `/` sends the conversation to `POST /chat` and shows user and assistant turns (tool turns kept but hidden)
- [x] Drag-and-drop semester planner that calls `/plans/check` live
  - [x] `/plan` page: add courses per semester, drag them between semesters, prereq problems shown on each course with its catalog link
- [x] Shareable plan links
  - [x] `saved_plans` table; `POST /plans` stores a plan under a random id, `GET /plans/{id}` reads it back
  - [x] "Share plan" on `/plan` saves the plan and copies a `/plan?id=…` link; opening the link loads it

## Week 7: Evals
- [ ] 50+ real advising questions across colleges with known answers
  - [x] `python -m gopher_path.evals cases.jsonl` runs each question through the agent; a case passes when the answer names every `expect` course and no `reject` course
  - [x] A malformed case (no question, `expect`/`reject` not a list of course codes, bad JSON) stops the run with its file and line number
- [ ] CI runs evals on every PR; track accuracy over time
  - [x] `.github/workflows/ci.yml` runs the backend tests on every PR and push to main (evals step still to add: needs a cases file, a loaded database and `OPENAI_API_KEY`)
  - [x] `--history FILE` appends each run's overall and per-college accuracy to a JSONL history
  - [x] `--min-accuracy 0.8` exits 1 when accuracy falls below the threshold (or there are no cases), so CI can gate on it

## Week 8: Launch
- [ ] Beta with ~20 students from different colleges
- [ ] r/uofm, club Discords, college advising newsletters
- [ ] Usage analytics: weekly active users, plans created, questions asked
