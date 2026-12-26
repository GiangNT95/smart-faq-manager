# Smart FAQ Manager

Users submit questions. An LLM drafts an answer from the FAQ, citing the entries it used, and an
admin approves, edits or rejects it before the user sees it. Approved answers can be added back
to the FAQ.

Design, assumptions and trade-offs: [docs/DESIGN.md](docs/DESIGN.md).

## Run with Docker

```bash
cp .env.example .env        # optional: defaults use the mock LLM
docker compose up --build
```

To use Claude, set `LLM_PROVIDER=claude` in `.env` and either run `ant auth login` (local runs)
or set `ANTHROPIC_API_KEY` (needed inside Docker).

- Frontend: http://localhost:5173 (switch between User and Admin at the top)
- API docs: http://localhost:8000/docs
- Health: http://localhost:8000/health

If port 5432 or 8000 is taken on your machine, set `POSTGRES_PORT` or `BACKEND_PORT` in `.env`
(the URLs above then use that port). Ports are bound to 127.0.0.1 only. To start again with an
empty database and a fresh seed, run `docker compose down -v`.

The backend runs migrations and loads the demo FAQ (`backend/seed/kb_entries.json`) on start.

## Run locally

```bash
docker compose up -d db

cd backend
python -m venv .venv
.venv/Scripts/activate            # Windows; on macOS/Linux: source .venv/bin/activate
pip install -e ".[dev]"
alembic upgrade head
python -m app.scripts.seed
uvicorn app.main:app --reload

cd ../frontend
npm install
npm run dev
```

## Checks

```bash
cd backend
ruff check . && ruff format --check .
pytest                       # tests marked db are skipped when Postgres is not reachable
python -m eval.run_eval      # evaluation set; not in CI (see docs/DESIGN.md section 7)

cd frontend
npm run lint && npm run format:check && npm run build
```

CI (GitHub Actions) runs the same checks on every push and pull request.

## Project structure

```
backend/
  app/
    api/            routes: questions, admin, health
    core/           settings, JSON logging, request id middleware, mock auth
    db/             SQLAlchemy engine and session
    models/         kb_entries, questions, suggestions, reviews
    schemas/        Pydantic request and response models
    repositories/   database queries
    services/       business rules and status changes
    llm/            provider interface, mock, Claude, prompt, output parsing
    scripts/seed.py load the demo FAQ
  alembic/          migrations
  seed/             demo FAQ data
  eval/             evaluation set and runner
  tests/
frontend/
  src/
    pages/          Ask, Review queue, Knowledge base
    api.ts          fetch wrapper with identity headers
    types.ts        mirrors backend schemas
docs/DESIGN.md
```

## Scaffold status

Remove this section when the work is done.

| Part | Status |
|---|---|
| Settings, JSON logs, request id, mock auth, `/health` | Done |
| Models, initial migration, seed script | Done |
| LLM interface, mock provider, prompt (cache-friendly), output validation | Done, tested |
| Claude provider (`llm/claude.py`): structured output, prompt caching, refusal fallback | Done, tested with a fake client |
| Request schemas and review validation | Done, tested |
| Routes for every endpoint in the design doc | Done |
| User flow: `services/drafting.py`, `services/questions.py` (submit, list, get) | Done, tested |
| Admin flow: `services/reviews.py` (queue, detail, review, regenerate, stats) | Done, tested |
| KB management: `services/kb.py` (list, create, edit, archive) | Done, tested |
| Frontend: shell, role switcher, ask page, lists | Done |
| Frontend: review screen (draft next to sources, approve / edit / write / reject, regenerate), stats, topic filter | Done, not browser-tested yet |
| Frontend: KB editing (add, edit, archive, search) | Done, not browser-tested yet |
| Demo FAQ (`seed/kb_entries.json`, 25 entries) | Done, validated by `tests/test_seed_data.py` |
| Evaluation set (`eval/eval_set.json`, 35 cases) | Done; mock scores 14/35, Claude not run yet |
