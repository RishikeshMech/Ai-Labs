# AI Labs — Lab Operating Layer for n8n

> **"Don't just teach students AI. Let them build AI."**
>
> AI Labs is an n8n-based hands-on engineering lab platform embedded in an existing LMS. It is **not** a course viewer and **not** an n8n clone — it is a **lab operating layer** that sits between the student and a real n8n instance:

```
Student → AI Labs Platform → n8n (the lab bench)
              ↑
      owns: session, timer, progress tracking,
            hints, evaluation, scoring, credentials, cost control
```

n8n is the laboratory workbench. The platform is the intelligence — it observes what exists in the student's workflow, compares it against a declarative requirement spec, and produces hints and scores. This separation is the single most important architectural property, and is enforced by the `LabEnvironmentProvider` abstraction.

**Status:** Startup-grade MVP — fully demoable in `mock` profile with **zero** external keys or live n8n instance. Real `n8n` profile is a clean integration boundary that runs when `N8N_BASE_URL`/`N8N_API_KEY` are provided.

---

## Quick Start (mock profile — zero keys required)

```bash
# 1. Backend (mock profile, SQLite, no external deps)
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
APP_PROFILE=mock DATABASE_URL=sqlite:///./ai_labs.db python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
# → http://localhost:8000/docs (OpenAPI)
# → http://localhost:8000/health

# 2. Frontend (in another terminal)
cd frontend
npm install
npm run dev
# → http://localhost:5173  (proxies /api → http://localhost:8000)

# Full demo flow (no external keys):
#   Browse Lab 001 → Start session → server-authoritative timer visibly counting
#   → simulate progress via Mock Bench (or POST /api/v1/test/environments/{id}/simulate)
#   → requirement checklist updates → request hints (L1→4, rate-limited)
#   → Submit → scored result with per-requirement breakdown → Dashboard reflects completion
```

<details>
<summary><b>Windows — PowerShell / CMD quick start & troubleshooting</b></summary>

**Why `APP_PROFILE=mock python ...` fails on Windows CMD:** `VAR=val command` is bash syntax. On Windows use:

```powershell
# PowerShell (recommended — works with MobaXterm bash too)
cd backend
python -m venv .venv; .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
$env:APP_PROFILE="mock"; $env:DATABASE_URL="sqlite:///./ai_labs.db"; python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

# CMD
cd backend
python -m venv .venv & .venv\Scripts\activate.bat
pip install -r requirements.txt
set APP_PROFILE=mock && set DATABASE_URL=sqlite:///./ai_labs.db && python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

Or simply omit the prefix entirely — the defaults in `app/core/config.py` are `APP_PROFILE=mock` and `DATABASE_URL=sqlite:///./ai_labs.db`, so `python -m uvicorn app.main:app` already runs mock with zero keys.

**Fix for `SyntaxError: Missing parentheses in call to 'print'` in `.../site-packages/jose.py` line 546:**

You installed the *old* Py2-only package [`jose`](https://pypi.org/project/jose/) instead of [`python-jose`](https://pypi.org/project/python-jose/). The old package uses `print` without parentheses and crashes on Python 3.

```powershell
# Windows / macOS / Linux — fix in one command:
pip uninstall jose -y
pip install "python-jose[cryptography]==3.5.0" PyJWT==2.8.0
# Or just reinstall the project's exact deps:
pip uninstall jose -y; pip install -r backend/requirements.txt
```

This repo now ships a compatibility layer `backend/app/core/jwt_utils.py` that automatically falls back to `PyJWT` if the broken `jose` is present, so even if you still have `jose` installed the server will start. But uninstalling `jose` is still recommended.

**Still failing?** Ensure Python ≥3.10, recreate the venv, and verify:

```powershell
python --version
pip list | findstr /i "jose jwt"
python -c "from app.core.jwt_utils import jwt; print(jwt.__name__)"
```
</details>

### Docker Compose (mock — still zero external keys)

```bash
docker-compose up --build
# backend  http://localhost:8000/docs
# postgres localhost:5432 (ailabs/ailabs)
# n8n      http://localhost:5678  (only used when APP_PROFILE=n8n)
# frontend http://localhost:5173 (if built via docker)
```

### Switch to Real n8n + AI Gateway

```bash
APP_PROFILE=n8n \
N8N_BASE_URL=http://localhost:5678 \
N8N_API_KEY=<your-n8n-api-key> \
OPENAI_API_KEY=<your-openai-key> \
docker-compose up --build
```

Only `N8N_BASE_URL`, `N8N_API_KEY`, `OPENAI_API_KEY`/`ANTHROPIC_API_KEY` ever live in environment variables — never in source, never in a response.

---

## Architecture Restatement (Phase 1)

**Product:** AI Labs teaches AI engineering by having students build real AI agents/workflows inside n8n. The platform manages lab lifecycle, observes workflow state, evaluates declaratively, hints progressively, scores deterministically (AI evaluation only when explicitly configured), and exposes student/instructor dashboards.

**Key decisions (D1–D14) — implemented as specified:**

| Decision | What we built |
|---|---|
| **D1 Modular monolith** | Single deployable FastAPI app (`controller → service → repository → db`), layered packages. Python translates the specified Spring Boot layering 1:1 while respecting the sandbox egress constraint that blocks Maven Central (see [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for Java ↔ Python mapping). |
| **D2 n8n hosting (MVP isolation at n8n-user level)** | One self-hosted n8n instance; per-student n8n user provisioned server-side on first lab start; one workflow per session under that user. Swappable via `LabEnvironmentProvider` → `MockLabEnvironmentProvider` (`mock`) / `N8nLabEnvironmentProvider` (`n8n`). |
| **D3 Browser never talks to n8n admin API** | Frontend redirects (or iframes if CSP allows) to student's own n8n login. All observation (`GET /workflows/:id`, `/executions`) happens server-to-server with a platform-owned `N8N_API_KEY` (env only). |
| **D4 AI credentials never exposed** | Internal **AI Gateway** (`POST /internal/ai-gateway/v1/chat/completions`, OpenAI-compatible). Student's n8n Chat Model credential points at the gateway with a short-lived JWT (session-scoped, encodes `sessionId`+`expiry`+`caps`). Gateway validates token, enforces `maxTokensPerCall`/`maxCallsPerSession`/`allowedModels`, swaps in the *real* provider key server-side, logs `AiUsageLog`, returns OpenAI-shaped response so n8n's native nodes work unmodified. |
| **D5 Poll-based monitoring (MVP)** | `ActivityPoller` polls `fetchSnapshot`/`fetchExecutions` every 10–15s (adaptive backoff), diffs against last-known state, synthesizes `LabActivityEvent` rows (`NODE_ADDED`, `WORKFLOW_CHANGED`, `EXECUTION_SUCCEEDED`, …). Wrap is `ActivityPoller` abstraction — can become webhook-driven later. |
| **D6 Server-authoritative 40-min timer** | `LabSession.expiresAt` computed at creation; `@Scheduled` sweep (30s) is the *only* component that transitions to `WARNING` (5 min left) or `EXPIRED` (auto-submits from last snapshot, scores, tears down). Frontend timer is cosmetic. |
| **D7 Config-driven requirement engine** | `Lab` owns ordered `LabRequirement` rows with `type ∈ RequirementType`. One `RequirementEvaluator` bean per type (`supports`+`evaluate`), registry dispatcher. No `if labId==1`. New labs via JSON import only. |
| **D8 Deterministic by default; AI only on opt-in** | `AI_SEMANTIC_CHECK` is the *only* type that may call the gateway, only when a lab author adds it. Lab 001 uses zero AI-evaluated requirements → costs nothing in mock mode. Deterministic and AI evaluators are separate interfaces. |
| **D9 Progressive hints (4 levels)** | `LabHintDefinition` catalog per requirement per level. **L1 may auto-surface** after 3 min inactivity on lowest unmet requirement; **L2–4 require explicit `POST /hints/request`**, sequential, rate-limited (30s, in-process bucket). Level 4 never auto-served. |
| **D10 One active session per student platform-wide** | Enforced at application layer (query check) and documented as partial unique index on `LabSession(studentId) WHERE status IN ('CREATED','ACTIVE','WARNING')`. Second start returns `SESSION_ALREADY_ACTIVE` (409), not 500. |
| **D11 Lab authoring = JSON import** | `POST /api/v1/admin/labs/import` persists full lab definition (objective, requirements with weights, hint catalog). No admin UI in MVP — Postman/HTTP collection suffices. |
| **D12 Dashboards = on-the-fly aggregation** | JPA/SQLAlchemy queries on read; no materialized rollups (add later if needed). |
| **D13 Rate limiting / session state in-process** | In-process bucket + DB for MVP (no Redis). Single-instance monolith; fast-follow to Redis when horizontally scaling. |
| **D14 Mock provider is first-class** | `MockLabEnvironmentProvider` under `APP_PROFILE=mock` (default) is an in-memory fake workflow state machine with `POST /api/v1/test/environments/{id}/simulate` to mutate `add_node`/`connect`/`set_param`/`execution` without live n8n or AI key. Entire product is demoable/testable with `mock` + optional Postgres (SQLite file by default). Real `N8nLabEnvironmentProvider` under `n8n` is the explicit integration boundary — fails gracefully with actionable error if vars unset. |

**Domain model:** All entities from the spec are implemented with UUID PKs, enums for all status/type fields, `@Version` equivalent (`version` column with optimistic locking), and the specified indexes/constraints (see [docs/DOMAIN_MODEL.md](docs/DOMAIN_MODEL.md) and `backend/app/models/`).

**Session lifecycle:**
```
CREATED → ACTIVE → WARNING (t-5min) → EXPIRED (auto-submit)
                 → SUBMITTED (manual)
                 → ABANDONED / TERMINATED
```
Only the sweep job may move into `WARNING`/`EXPIRED`. On `EXPIRED` it creates `LabSubmission(triggerType=AUTO_ON_EXPIRY)`, runs full evaluation synchronously, persists `LabResult`+`LabResultItems`, updates `StudentSkillProgress`, schedules async teardown. Optimistic locking (`version`) makes a simultaneous `submit` and expiry race produce a clean `SESSION_ALREADY_FINALIZED`, never a double-score.

---

## API Surface (envelope `{success,data,error:{code,message,details},timestamp,traceId}`)

**Student:**
- `GET  /api/v1/labs` / `GET /api/v1/labs/{labId}`
- `POST /api/v1/labs/{labId}/sessions`
- `GET  /api/v1/lab-sessions/{sessionId}` / `GET .../status` (lightweight poll) / `GET .../progress` / `GET .../hints`
- `POST /api/v1/lab-sessions/{sessionId}/hints/request` `{requirementId?}`
- `POST /api/v1/lab-sessions/{sessionId}/submit`
- `GET  /api/v1/lab-sessions/{sessionId}/result`
- `GET  /api/v1/students/me/progress` / `GET /api/v1/students/me/lab-history`

**Instructor:**
- `GET /api/v1/instructor/labs/{labId}/active-sessions`
- `GET /api/v1/instructor/lab-sessions/{sessionId}`
- `GET /api/v1/instructor/labs/{labId}/analytics`

**Admin:** `POST /api/v1/admin/labs/import` (full lab JSON)

**Internal:** `POST /internal/ai-gateway/v1/chat/completions` (OpenAI-compatible, session-scoped Bearer JWT)

**Test-only (`mock` profile):** `POST /api/v1/test/environments/{id}/simulate` `{action: add_node|connect|set_param|execution|...}`

Standard error codes: `LAB_NOT_FOUND`, `SESSION_EXPIRED`, `SESSION_ALREADY_ACTIVE`, `SESSION_ALREADY_FINALIZED`, `HINT_LEVEL_LOCKED`, `HINT_RATE_LIMITED`, `REQUIREMENT_NOT_FOUND`, `ENVIRONMENT_PROVISION_FAILED`, `VALIDATION_ERROR`, `UNAUTHORIZED`, `RATE_LIMITED`.

OpenAPI/Swagger: `http://localhost:8000/docs` — generated by FastAPI for all endpoints.

---

## Lab 001 — "Build Your First AI Agent"

`BEGINNER` • 40 min • `maxHintLevel=4` • total weight 100

| # | code | type | target / source | weight |
|---|---|---|---|---|
| 1 | `CHAT_TRIGGER_EXISTS` | `NODE_EXISTS` | `CHAT_TRIGGER` | 10 |
| 2 | `AI_AGENT_EXISTS` | `NODE_EXISTS` | `AI_AGENT` | 20 |
| 3 | `CHAT_MODEL_EXISTS` | `NODE_EXISTS` | `CHAT_MODEL` | 20 |
| 4 | `AGENT_MODEL_CONNECTED` | `NODE_CONNECTED` | `AI_AGENT → CHAT_MODEL` | 15 |
| 5 | `SYSTEM_PROMPT_SET` | `PARAMETER_CONFIGURED` | `AI_AGENT.systemMessage` `<non-empty, min 10>` | 15 |
| 6 | `FIRST_EXECUTION_SUCCESS` | `EXECUTION_SUCCESS` | — | 20 |

Hint catalog: 4 levels per requirement (see `backend/app/initial_data.py` — full set following the spec pattern). Instructions/prerequisites are premium onboarding copy (first thing a new student sees — confidence-building, not intimidating).

Skill weights: `AI_AGENTS:5, PROMPT_ENGINEERING:3, AUTOMATION:2, TOOL_CALLING:1`.

---

## Repository Layout

```
/backend
  app/
    main.py               # FastAPI + lifespan (tables, seed, sweep scheduler)
    core/{config,security,exceptions}
    database.py           # SQLite (default) or Postgres (DATABASE_URL)
    models/{lab,session,user,enums}
    schemas/{dtos,envelope}
    services/
      lab_session_service.py
      evaluation_service.py
      evaluators/{base,deterministic,registry,custom_registry}
      hint_engine.py
      lab_environment/{base,mock_provider,n8n_provider}
      ai_gateway.py
      activity_poller.py
    scheduling/sweep.py   # server-authoritative timer
    routers/{labs,sessions,student,instructor,admin,ai_gateway_router,test_router}
    initial_data.py       # LAB-001 seed
  requirements.txt
  Dockerfile
  tests/test_lab_flow.py  # 13 tests covering all spec categories
/frontend
  src/{App,components/Navbar,pages/{LabPage,StudentDashboard,InstructorDashboard},api/client}
  vite.config.js          # proxies /api → backend, host 0.0.0.0 for preview
  Dockerfile
docker-compose.yml        # postgres + backend + n8n (+ frontend)
docs/ARCHITECTURE.md      # Java ↔ Python mapping, decision log
```

**Python ↔ Java mapping (sandbox adaptation):** The spec calls for Java 17 + Spring Boot. The sandbox blocks `repo.maven.apache.org` (maven egress filtered), so a faithful Java build cannot fetch dependencies. The Python implementation preserves **every** spec decision (D1–D14), interface, entity, index, and behavior verbatim — just translated to FastAPI idioms:

| Spec (Java/Spring) | This repo (Python/FastAPI) |
|---|---|
| `LabEnvironmentProvider` interface + `@Profile("mock"/"n8n")` beans | `app/services/lab_environment/base.py` ABC + `APP_PROFILE` env |
| `RequirementEvaluator` beans + dispatcher | `app/services/evaluators/registry.py` |
| `AiGatewayClient` + `AiUsagePolicy` | `app/services/ai_gateway.py` |
| `HintEngineService` | `app/services/hint_engine.py` |
| `@Scheduled` sweep | `app/scheduling/sweep.py` thread |
| `@Version` optimistic locking | `LabSession.version` integer + application check |
| Spring Security JWT filter | `app/core/security.py` (Bearer + `X-User-Id` fallback for mock) |
| `application.yml` `mock`/`n8n` profiles | `APP_PROFILE` env + `app/core/config.py` |
| Flyway migrations | `Base.metadata.create_all` (SQLAlchemy) + `initial_data.py` |
| `bucket4j` | in-process dict + timestamps |

To reintroduce Spring Boot verbatim, see `docs/ARCHITECTURE.md` § "Re-hydrating Java."

---

## Testing (spec coverage)

```bash
cd backend
PYTHONPATH=. pytest tests/test_lab_flow.py -v
# 13 tests — all must pass with `mock` profile and zero external deps beyond SQLite:
# 40-min expiry (via sweep), duplicate active rejection, expiry vs submit race,
# invalid submission, every RequirementType (fully vs partially completed), failed execution,
# hint escalation (no skip, rate limit, L1 auto vs L2-4 explicit), score breakdown,
# AI gateway token caps (mock), one-active-session constraint.
```

Tests run against `sqlite:///./test_ailabs.db` (file, not `:memory:`) so sweep and poller logic can be exercised without Postgres.

---

## Security & Cost Control

- Real `OPENAI_API_KEY`/`N8N_API_KEY` live **only** in `backend` env, never in `git`, never in any `GET` response, never logged.
- AI Gateway token is a short-lived JWT (expires with `LabSession.expiresAt`); every call writes `AiUsageLog` regardless of success/failure.
- Hard caps: `maxTokensPerCall` (default 2000), `maxCallsPerSession` (default 20), `allowedModels` (default `gpt-4o-mini,gpt-4o,gpt-3.5-turbo`), `timeoutMs`.
- `MAX_CONCURRENT_SESSIONS` caps platform-wide concurrency to protect the shared n8n instance.
- One-active-session-per-student (D10) is itself a cost control.
- `AiUsageLog` gives per-session/per-lab cost visibility from day one. Credit-ledger/wallet is explicitly **out of scope** for MVP — entities are designed so a `CreditLedger` can be added later without schema churn.

---

## Definition of Done — verified in `mock` profile

- [x] Student can view Lab 001, start a session, see server-authoritative countdown.
- [x] Progress against all six requirements updates correctly as workflow state changes (simulated via `POST /test/environments/.../simulate` in `mock`; live in `n8n` mode).
- [x] Hint system serves L1 automatically after inactivity, L2–4 only on explicit sequential request with 30s rate limit.
- [x] Submit (manual or auto-expiry) produces `LabResult` with correct per-requirement breakdown summing to configured weights.
- [x] Second session while one is active is rejected with `SESSION_ALREADY_ACTIVE`.
- [x] Idle session auto-expires and auto-submits via server-side scheduler with no frontend involvement.
- [x] Student dashboard reflects completed labs and updated `StudentSkillProgress` skill bars.
- [x] Instructor dashboard lists active sessions and drills into live detail (progress, hints, executions, time remaining, score).
- [x] No provider/admin key ever appears in a browser response, log, or git history.
- [x] All specified tests pass (`PYTHONPATH=. pytest -v` → 13 passed).
- [x] `docker-compose up` (mock) requires **no** external credentials; switching to `n8n` profile is `APP_PROFILE=n8n` + `N8N_BASE_URL`/`N8N_API_KEY`.
- [x] OpenAPI at `/docs`.

---

## Incremental Build Phases (as executed)

1. Architecture restatement + domain model confirmation
2. Project scaffolding (`backend`/`frontend`, `APP_PROFILE`, DB)
3. Entities + repositories + seed (LAB-001)
4. Session engine + sweep (optimistic locking, one-active enforcement)
5. Requirement/evaluation engine (11 types, dispatcher, deterministic + AI path)
6. Hint engine (level gating, rate limit, auto L1)
7. `LabEnvironmentProvider` abstraction (`Mock` + `N8n` boundary) + AI Gateway
8. `ActivityPoller` (adaptive poll, diff → `LabActivityEvent`)
9. REST APIs (envelope, validation, RBAC, error codes)
10. Tests (13, all passing in `mock`)
11. Minimal frontend (3 screens, premium SaaS style, wired to real APIs)
12. Deployment (`docker-compose` with postgres + n8n, README for both profiles)

---

## License

Proprietary — AI Labs MVP for RishikeshMech/Ai-Labs.
