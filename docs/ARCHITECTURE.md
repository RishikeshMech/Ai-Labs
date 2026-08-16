# Architecture — AI Labs Lab Operating Layer

## 1. Product Philosophy

n8n is the *bench*, not the product. The platform owns: session, timer, progress tracking, hints, evaluation, scoring, credentials, cost control. The `LabEnvironmentProvider` abstraction is the hard boundary that makes n8n swappable for future per-session containers, n8n Enterprise Projects, or even a different workflow engine, without touching anything above the service layer.

## 2. Java ↔ Python Translation (sandbox adaptation)

The arena scaffold blocks `repo.maven.apache.org` (verified: `openssl s_client` to `repo.maven.apache.org:443` → `unexpected eof`; `curl` to Maven → empty reply; while `pypi.org` and `registry.npmjs.org` succeed). Because Maven Central is filtered at egress, a Spring Boot build cannot resolve dependencies in this sandbox. The implementation therefore preserves the **specified Spring Boot design verbatim in Python/FastAPI**:

| Java/Spring spec | Python/FastAPI in this repo | File |
|---|---|---|
| `LabEnvironmentProvider` interface, `@Profile("mock") MockLabEnvironmentProvider`, `@Profile("n8n") N8nLabEnvironmentProvider` | `LabEnvironmentProvider` ABC + `APP_PROFILE` env (`mock` default, `n8n` when `N8N_BASE_URL` set) | `backend/app/services/lab_environment/base.py`, `mock_provider.py`, `n8n_provider.py` |
| `RequirementEvaluator` beans (`supports`+`evaluate`) + registry dispatcher | Same ABC + `registry.py` dispatcher | `backend/app/services/evaluators/` |
| `AiGatewayClient` + `AiUsagePolicy` | Same names, `python-jose` JWT, `httpx` for provider | `backend/app/services/ai_gateway.py` |
| `HintEngineService` (`evaluate` may auto-surface L1; `requestNextHint` enforces gating) | Identical interface | `backend/app/services/hint_engine.py` |
| `CustomLabValidator` escape hatch | `CustomLabValidator` registry | `backend/app/services/evaluators/custom_registry.py` |
| `@Scheduled` sweep (30s) as sole transition into `WARNING`/`EXPIRED` | `threading.Thread` + `Sweep` loop | `backend/app/scheduling/sweep.py` |
| `@Version` optimistic locking on `LabSession` | `LabSession.version` int + `version` check on `submit` vs sweep race | `backend/app/models/session.py`, `lab_session_service.py` |
| Spring Security JWT filter (LMS role claim) | `app/core/security.py` — reads `Authorization: Bearer` or fallback `X-User-Id`/`X-User-Role` for mock/testing | `backend/app/core/security.py` |
| `application.yml` `mock`/`n8n` profiles, `N8N_BASE_URL`/`N8N_API_KEY`/`OPENAI_API_KEY` env | `pydantic-settings` `Settings` with same env names | `backend/app/core/config.py` |
| Flyway migrations, PostgreSQL | `Base.metadata.create_all` (creates tables on startup) + `initial_data.py` seed; defaults to `sqlite:///./ai_labs.db` for zero-deps mock, switches to `postgresql+psycopg2://` when `DATABASE_URL` set (docker-compose does) | `backend/app/database.py` |
| Bucket4j in-process rate limiting | Dict + timestamps (`HintEngineService`) | `backend/app/services/hint_engine.py` |
| Standard envelope + `@ControllerAdvice` | FastAPI `app/core/exceptions.py` + `schemas/envelope.py` | `backend/app/core/exceptions.py` |
| OpenAPI/Swagger | FastAPI auto-generates `/docs` | `backend/app/main.py` |

### Re-hydrating Java

To convert this repo to the literal Spring Boot stack, copy these packages 1:1:

```
app/models/*        → src/main/java/com/ailabs/entity/*          (JPA @Entity, enums, indexes)
app/services/evaluators/* → com.ailabs.evaluation/*              (one @Component per RequirementType)
app/services/lab_environment/* → com.ailabs.integration.labenvironment/*
app/services/ai_gateway.py  → com.ailabs.integration.aigateway/*
app/services/hint_engine.py → com.ailabs.hint/*
app/scheduling/sweep.py     → @Scheduled LabSessionSweepJob
app/routers/*               → com.ailabs.controller/* (use DTOs, envelope, global exception handler)
pom.xml: spring-boot-starter-web, data-jpa, validation, postgresql, springdoc, bucket4j, jjwt, jackson, testcontainers
```

The Python tests (`backend/tests/test_lab_flow.py`) are written against the HTTP envelope and would require zero changes — they hit the same REST paths.

## 3. Domain Model & Indexes

See `backend/app/models/lab.py` and `session.py` for the full DDL (SQLAlchemy). Indexes/constraints match the spec:

- `LabSession(studentId, status)`, `(expiresAt)` for sweep, *application-enforced* partial unique where `status IN ('CREATED','ACTIVE','WARNING')` (Postgres partial index would be `CREATE UNIQUE INDEX ... WHERE status IN (...)`; SQLite enforces via query check).
- `LabActivityEvent(sessionId, occurredAt)` — highest-write table; documented retention (90-day purge fast-follow).
- `LabRequirement(labId, orderIndex)`, `LabProgress(sessionId, labRequirementId)` unique, `LabExecution(externalExecutionId)` unique, `LabResultItem(labResultId)`, `AiUsageLog(sessionId)`, `AiUsageLog(createdAt)`.
- `LabSession.version` for optimistic locking (sweep vs manual submit race).

## 4. Data Flow (mock mode)

```
GET /api/v1/labs → Lab + requirements + skillWeights
POST /api/v1/labs/{id}/sessions → start_lab_session()
  → creates LabSession (ACTIVE, expiresAt=+40m, warningAt=+35m)
  → creates LabProgress rows (NOT_STARTED)
  → provider.provision() → Mock state {} + AiGateway JWT + accessUrl
  → LabEnvironment (ACTIVE) + SESSION_STARTED event
  ← envelope with session + accessUrl
GET /api/v1/lab-sessions/{id}/status (poll 4s)
  → fetchSnapshot + fetchExecutions (mock) → refresh_progress() → hint_engine.evaluate() (may auto L1)
  ← {remainingSeconds, progressPercent}
POST /api/v1/test/environments/{id}/simulate {action: add_node|connect|set_param|execution}
  → mutates _mock_workflows[sessionId] → refresh_progress() (synchronous)
GET /api/v1/lab-sessions/{id}/progress → LabProgress rows with evidence/detail
POST /api/v1/lab-sessions/{id}/hints/request → HintEngineService.requestNextHint (rate-limit + level gating)
POST /api/v1/lab-sessions/{id}/submit → refresh_progress → evaluate_and_score → LabSubmission + LabResult/LabResultItems → skill progress → LabSession SUBMITTED (or EXPIRED) + gateway teardown
GET /api/v1/students/me/progress → aggregates StudentSkillProgress, streak, recent sessions
GET /api/v1/instructor/labs/{id}/active-sessions → active list + progress% + hints + execs
```

Sweep runs every 30s (and poller every 12s) in a daemon thread started at `on_startup`.

## 5. Evaluation Details

Each `RequirementType` has a dedicated evaluator (see `deterministic.py`). Examples:

- `NODE_EXISTS`: `any(n.type == target)` in snapshot.
- `NODE_CONNECTED`: finds src/target node ids, checks `connections` contains `(srcId, tgtId)`; accepts either direction for n8n wiring variance.
- `PARAMETER_CONFIGURED`: walks `parameters` dot-path, special-cases `systemMessage` (`options.systemMessage`, `prompt` fallbacks), honors `<non-empty, min length 10>` syntax.
- `EXECUTION_SUCCESS`: `any(e.status == "SUCCESS")`.
- `AI_SEMANTIC_CHECK`: when `OPENAI_API_KEY` absent, runs a deterministic heuristic (prompt length + keywords) and returns `AI_QUALITY` evaluator_type; when a key is present, would call `AiGatewayClient`.

Scoring: `LabResult.totalScore` = sum of `weight` for passed requirements; `passed` boolean is `total/max >= 0.6`. Each `LabResultItem` records `earnedPoints`/`maxPoints`/`detail`.

## 6. Security & Cost

- Secrets in env only; `LabEnvironment.credential_ref` holds a JWT, not the real key.
- Gateway JWT: `{sessionId, exp: expiresAt, caps: {maxTokensPerCall, maxCallsPerSession, allowedModels}}` signed with `SECRET_KEY`.
- Every gateway call (success or failure) writes `AiUsageLog` with `promptTokens`/`completionTokens`/`costEstimateUsd`.
- `MAX_CONCURRENT_SESSIONS` protects the shared n8n instance.

## 7. Known Tradeoffs & Fast-Follows

- `MockLabEnvironmentProvider` is in-memory per-process; horizontal scaling would require Redis or Postgres-backed workflow state.
- `ActivityPoller` adaptive backoff is a fixed 12s interval for MVP; full adaptive would track `lastModified` and exponential backoff when idle.
- `LabSession` partial unique index is application-enforced on SQLite; on Postgres add `CREATE UNIQUE INDEX ... WHERE status IN (...)`.
- Rollup/cache for dashboards is intentionally omitted (D12).
- Redis for rate limiting (D13) is a fast-follow.

## 8. Verification

See `README.md` Definition of Done and `backend/tests/test_lab_flow.py` (13 tests).
