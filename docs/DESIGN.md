# Smart FAQ Manager: Design Doc

Status: draft, implementation in progress.

## 1. Problem
Agents/users submit questions. The system uses AI to suggest answers from a knowledge base. Admins approve, edit or reject the suggestions.

## 2. Assumptions
The brief is a single overview paragraph, so these are my own assumptions:

- Every AI answer is a **suggestion**: an admin reviews it before the user sees it.
- The knowledge base is demo data: 20-30 Q&A pairs rewritten from TP's public [shareholder FAQ](https://www.tp.com/en-us/investors/individual-shareholders/faq-and-glossary/). I chose it because it is real, public and related to the company. It is not an official source: I avoid entries with figures or dates that go out of date, and the UI labels all answers "demo data".
- English only, low traffic, one knowledge base.
- Authentication is mocked with two roles, `user` and `admin`, sent as `X-User-Id` and `X-Role` headers. The UI has a role switcher.

**Out of scope:** real SSO, file ingestion, multi-language, chat history, answering without admin review, cloud deployment (see section 12).

## 3. Solution
Stack: React, Python (FastAPI), PostgreSQL, Docker Compose. The LLM is Claude (`claude-opus-5-5`) through the official Anthropic SDK, behind an interface so the provider can be swapped. `LLM_PROVIDER=mock` runs the app without credentials, using simple keyword matching.

### Flow
1. User submits a question. It is saved as `pending_review` and the user gets a response at once; the next two steps run in the background.
2. One LLM call receives the question and all FAQ entries, and drafts an answer using only those entries, citing the ones it used.
3. The server validates the output and saves it as a suggestion. The user sees "waiting for review".
4. Admin sees the draft next to the cited entries, then approves it, edits it, writes a new answer, or rejects with a reason.
5. The user sees the approved answer, or the rejection reason.
6. When approving, admin can **add the pair to the FAQ**, after checking or rewording the question. Next time a similar question comes in, the LLM already has this answer to draft from.

If the FAQ does not cover the question, the LLM returns no draft instead of guessing. If the LLM call fails or returns invalid output, the question stays in the queue without a draft. Nothing reaches the user without an admin.

```mermaid
flowchart TD
    A[User submits question] --> B[One LLM call:<br/>question + all FAQ entries]
    B --> C{Server validates<br/>JSON and cited IDs}
    C -- draft --> D[Admin queue:<br/>draft next to cited entries]
    C -- "no draft: FAQ insufficient,<br/>LLM error or invalid JSON" --> E[Admin queue:<br/>admin writes the answer]
    D --> F{Admin review}
    E --> F
    F -- "approve / edit / write" --> G[User sees answer]
    F -- "reject + reason" --> H[User sees reason]
    G -. "add to FAQ (optional)" .-> I[(kb_entries)]
    I -. "used in next LLM calls" .-> B
```

Question status:

```mermaid
stateDiagram-v2
    [*] --> pending_review: submitted
    pending_review --> answered: approve / edit / write
    pending_review --> rejected: reject with reason
```

### LLM call
The prompt puts the instructions and the FAQ (active entries ordered by id) in the system prompt with a cache breakpoint, and the user's question in the user turn. The shared part is then identical in every call, so it is cached (section 5). Existing topic labels also go after the breakpoint, since they change often.

Structured outputs constrain the response to this JSON shape, so it always parses:

```json
{
  "draft": "Dividends are usually paid in ...",
  "cited_entry_ids": [12, 15],
  "reason": "Entries 12 and 15 cover dividend payment dates",
  "topic": "dividends"
}
```

- The prompt tells the model to use only the given entries and to return `"draft": null` when they do not answer the question.
- The server checks that every cited ID exists. A draft that cites unknown IDs, or no IDs, is discarded and the question stays in the queue without a draft.
- `reason` is shown to the admin. I do not ask the model for a confidence score, because self-reported scores are unreliable; the evaluation set measures quality instead.
- `topic` is a short label, chosen from existing labels where possible. Admins can filter the queue by topic, so similar questions are reviewed together.

### Data model
| Table | Main fields |
|---|---|
| `kb_entries` | id, question, answer, source_url, created_from_question_id (nullable), updated_at, archived_at |
| `questions` | id, user_id, text, status, topic, created_at |
| `suggestions` | id, question_id, draft, cited_entry_ids, reason, model, latency_ms, input_tokens, cached_tokens, error, created_at |
| `reviews` | id, question_id, admin_id, action, final_answer, reason, had_draft, created_at |

The answer a user sees is the latest `reviews.final_answer`. `reviews.had_draft` records whether a draft existed at review time; the approval metric is `approve` reviews divided by non-reject reviews that had a draft (an `edit` or a `write` over a draft both count as not approved). Deleting a KB entry archives it, so cited entries in past suggestions stay traceable. Schema changes go through Alembic migrations.

### API
| Endpoint | Purpose |
|---|---|
| `POST /questions` | Submit a question |
| `GET /questions` | The current user's questions |
| `GET /questions/{id}` | Status, answer, or rejection reason |
| `GET /admin/questions?status=&topic=` | Review queue or history, filtered by status and topic |
| `GET /admin/questions/{id}` | Question, draft and cited entries |
| `POST /admin/questions/{id}/review` | Approve, edit, write or reject; optionally add to FAQ. Approve and edit name the draft (`suggestion_id`); 409 if a newer one exists |
| `POST /admin/questions/{id}/regenerate` | Retry the LLM draft, e.g. after an outage |
| `GET/POST /admin/kb`, `PUT/DELETE /admin/kb/{id}` | Manage FAQ entries |
| `GET /admin/stats` | Queue size, share of drafts approved without edits, LLM error count |
| `GET /health` | Liveness and database connectivity |

## 4. Reliability, security and observability

### Reliability
- Each LLM call has a 30-second timeout.
- Timeouts, rate-limit (429) and server (5xx, overloaded) errors are retried twice by the Anthropic SDK, with exponential backoff that honours `retry-after`. The app adds no retry loop of its own, so a failure is never retried twice over.
- If Claude declines a request (`stop_reason: refusal`), the API re-runs it on a fallback model within the same call (server-side fallback, `fallbacks: "default"`). A refusal that remains counts as a failure.
- After the last failure, or on output cut off at `max_tokens`, the error is saved in `suggestions.error` and the question stays in the queue without a draft. Admins can still answer it, or regenerate the draft later.
- The question is saved and the response sent before the LLM call, so a slow provider never keeps the user waiting and a crash never loses a question.
- The draft is made in an in-process background task (FastAPI `BackgroundTasks`). If the process stops midway, that draft is lost: the question stays in the queue without one, and an admin can regenerate it.
- No database connection is held during the LLM call, so slow calls do not use up the connection pool.

### Security
- Every `/admin` endpoint checks the admin role; users can read only their own questions.
- Input is validated with Pydantic schemas; questions are limited to 1,000 characters.
- Secrets come from environment variables. The repo has `.env.example` and no real keys.
- Prompt injection: the model gets no tools, and its output reaches only admins, never users directly.
- Stored prompt injection: FAQ entries are part of every prompt, so a user's text is not copied into the FAQ as is. The admin must send the wording to store (`faq_question`), and the prompt tells the model to treat FAQ entries as data. This lowers the risk; it still depends on the admin reading the text.
- Personal data in questions: masking before the LLM call is planned, not built (section 6).

### Observability
- Structured JSON logs. A middleware gives each request an ID, and every log line carries `request_id` and, where relevant, `question_id`.
- Each LLM call logs model, latency, input and cached tokens, retries and error. The same values are stored on the suggestion, so they can be queried later.
- `/health` reports database connectivity for container health checks.
- The admin page shows `/admin/stats`: queue size, share of drafts approved without edits, LLM errors.

## 5. Trade-offs
| Decision | Gain | Cost |
|---|---|---|
| Admin reviews every answer | Nothing unchecked reaches users; follows the brief | Users wait; admin work grows with traffic |
| LLM drafts a new answer instead of returning a stored one | Fits each question, including multi-part ones | The draft can contain errors, so admin review is required |
| Send the whole FAQ to the LLM, no retrieval step | Simple; handles paraphrasing | Cost and latency grow with the FAQ. Mitigated by prompt caching: the FAQ is placed at the start of the prompt and is the same in every call, so it is cached and only the question is new. The cache is rebuilt when the FAQ changes, and a very small FAQ may be below the minimum cacheable length |
| Retries left to the Anthropic SDK | Honours `retry-after`; no code to maintain | Retry attempts appear in SDK logs (`ANTHROPIC_LOG=info`), not in the app's JSON logs |
| LLM call runs in an in-process background task | Submitting returns at once; no job queue to run | Drafts in progress are lost on restart (an admin regenerates them); calls share the server's thread pool, so many slow calls at once can still delay requests |
| Evaluation set runs manually, not in CI | CI needs no API key and costs nothing | Prompt regressions are caught only when someone runs it |
| Monolith | Fast to build and run | Parts cannot scale independently |
| Hosted LLM API | No model to operate | Cost, latency, data leaves our system |

## 6. Limitations and risks
Each mitigation is marked **[built]** if this version includes it, or **[planned]** if it does not.

- A draft can state things the cited entries do not say. The admin sees the draft next to its sources. **[built]**
- Admins may approve drafts without reading them closely. Showing sources helps **[built]**; sampling approved answers for audit **[planned]**.
- Answers are only as good and as current as the knowledge base. Admins can edit and archive entries. **[built]**
- Topic labels can be inconsistent. The model is asked to reuse existing labels. **[built]**
- User text may attempt prompt injection. The model gets no tools, and its output reaches only admins. **[built]**
- Questions may contain personal data. Mask it before calling the LLM and set a retention period. **[planned]**
- Mock authentication is not secure and must be replaced by SSO before real use. **[planned]**

## 7. Quality: testing, CI and code standards

### Testing
- Unit tests for status transitions, output validation and fallback paths (API error, refusal, truncated output, invalid JSON, unknown cited ID), with a fake LLM.
- The Claude provider is tested against a fake SDK client: prompt caching layout, structured output, fallbacks, usage parsing and error mapping, without calling the API.
- API tests for role checks and input validation.
- One end-to-end test: submit an uncovered question, write an answer, add it to the FAQ, ask a similar question, and check that the new draft cites the new entry.
- Evaluation set: sample questions with the entries a correct draft should cite, or "no draft" when the FAQ does not cover them. It includes paraphrases, multi-part questions and near-misses (e.g. buying vs selling shares). A script reports wrong citations and missed "no draft" cases.

### CI
GitHub Actions runs on every push and pull request:
- Backend: `ruff` lint and format check, Alembic migrations and `pytest` against a Postgres service container, using the mock LLM.
- Frontend: `eslint`, `prettier --check`, type check and production build.

### Code standards
- Backend layers: `api` (routes and schemas) -> `services` (business rules and status changes) -> `repositories` (database), with the LLM behind `llm/base.py` (`mock.py`, `claude.py`). Business rules are tested without HTTP or a real LLM.
- Formatters and linters run in CI and as pre-commit hooks.
- Small commits in build order, with clear messages.

## 8. Operating
| Symptom | Where to look | Action |
|---|---|---|
| New questions arrive without drafts | Logs: `llm_call` with an error outcome; `suggestions.error`; LLM error count on the admin page | Check provider status and API key. Admins keep answering manually; regenerate drafts once the provider recovers |
| Drafts appear late | Logs: LLM `latency_ms`; SDK retries with `ANTHROPIC_LOG=info` | Usually provider latency or rate limits; a lower `LLM_EFFORT` also shortens calls. Long-term fix: move the call to a job queue (section 12) |
| LLM cost rises | Logs and suggestions: `input_tokens` vs `cached_tokens` | Low cache hits mean the prompt prefix changes between calls (FAQ order, dynamic text) |
| Drafts get worse | Share approved without edits drops on the admin page | Run the evaluation set; compare against the last prompt or model change |
| App is down | `/health` and container logs | Check database connectivity and recent deploys |

## 9. Build priority
To fit the 4-6 hour budget, features are built in this order and cut from the bottom if time runs out:

1. **Must have:** submit -> LLM draft -> admin review -> user sees answer -> add to FAQ; mock LLM and Claude provider; fallback when the LLM call fails; unit and end-to-end tests.
2. **Should have:** CI, structured logs with LLM metrics, `/health`, draft shown next to cited entries, KB management, evaluation set, admin stats.
3. **Nice to have:** filtering the queue by topic, regenerate, pre-commit hooks.

## 10. Running
See [README.md](../README.md).

## 11. Time spent
To be added with the implementation.

## 12. Future
- **Answering without review**, to cut admin work as traffic grows. Questions that clearly match an approved FAQ entry would get its answer directly. This brings back the risk of a wrong match, so it would be rolled out in steps:
  1. A strict match rule: the entry must fully answer the question; anything partial or uncertain still goes to an admin.
  2. Shadow mode: for every question the system records whether it would have answered automatically and with which entry, without sending it. Admins work as usual and do not see this decision; the system compares it with what they approved.
  3. The evaluation set is rerun whenever the prompt or model changes.
  4. Auto-answering is enabled per topic, only where shadow mode shows it is accurate. Sensitive topics (tax, legal) stay human-reviewed, and a sample of automatic answers is audited.
- **Grouping near-duplicate questions** so one review answers the whole group. Wrong grouping would send one answer to questions that need different ones, so groups would be suggested to the admin, never applied automatically.
- **FAQ gaps page**: questions with no draft counted by topic, showing what to add to the FAQ first.
- **Job queue for LLM calls** (Redis + RQ) in place of the in-process background task, so drafts survive a restart and the number of workers caps concurrent LLM calls. A periodic job re-queues questions stuck in drafting, and workers are idempotent. If no job may be lost, or several consumers need the same event (drafting, notifications, analytics), move to RabbitMQ with Celery; the drafting code stays the same.
- **Retrieval step** (hybrid keyword and vector search, e.g. pgvector) before the LLM, sending only the top entries, once the evaluation set or cost and latency show that sending the whole FAQ no longer works.
- **Multiple clients**: a `tenant_id` on every table and one knowledge base per client.
- **Cloud deployment**: container images on a managed container service, managed PostgreSQL, secrets in a secret manager, logs and metrics in a central platform, infrastructure as code (Terraform).
- **Security**: SSO, PII masking and data retention, audit sampling of approved answers.
