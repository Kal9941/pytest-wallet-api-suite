# Wallet API — Design · pytest-wallet-api-suite

> **Date:** 2026-12-21 · **Status:** approved by the operator 2026-12-21 · **Backlog:** `ROADMAP.md` P0-01 (this doc) → P1-01…P1-07 (releases).
> Decisions marked **(operator)** were made by the operator in the design conversation; decisions marked **(builder call)** were made while writing and may be corrected at review.

## 1. Intent

A public portfolio repository that proves mid-level → advanced QA automation skills in **Python**, the gap left by the owner's other portfolios (Cypress, Playwright/TS, Selenium/Java, Appium). It tests a system built in this same repo — a **wallet & transfers API** — so the suite can exercise things a public demo site never allows: database locks, idempotency, contracts between services, property-based invariants.

Reader: recruiters and technical interviewers for international QA roles. Success = each release is a GitHub tag with green CI, a live Allure report and a README that a reviewer can verify in minutes.

## 2. Goals, non-goals, anti-goals

**Goals**
- Cover, release by release, from basic to advanced: pytest, Docker, Testcontainers, strict quality gates, property-based testing, API fuzzing, contract testing between microservices, UI testing with accessibility and visual checks, load testing, and a written test strategy.
- Money is never created, lost or duplicated — and the suite proves it, not just asserts examples.
- Every number in the README comes from CI or from `.agents/`.

**Non-goals**
- A real payment product: no real banks, no PSP integration, no KYC.
- Production deployment or cloud infrastructure.
- Multi-currency before v1.0 (operator).

**Anti-goals (failure even if it "works")**
- Tests that pass without being able to fail (assertions inside `if`, mocks that contradict the real system).
- Showcase specs disconnected from the domain ("a test that uses Hypothesis" instead of "a test that proves conservation of money").
- Mocking the database: all DB-touching tests use a real PostgreSQL via Testcontainers (operator).
- A release tagged with a red or skipped gate.

## 3. Constraints

- Single public repo holding the wallet API, the antifraud service (from v0.4), the UI (from v0.5) and all tests (operator).
- Python 3.13, managed by **uv** (operator).
- Everything runs locally with Docker installed and nothing else besides uv; CI runs the same commands.
- No secret committed; `.env.example` only; `.agents/check-private.sh` must print `OK` before every commit.
- Conventional Commits in English, no AI attribution; code, comments and docs in English.
- ACF v2.4.0 DEV profile governs the agent sessions (`.agents/`), `[R-TDD]` on every change.

## 4. Approaches considered

| Topic | Options | Chosen (by) | Why |
|---|---|---|---|
| App stack | uv + FastAPI + SQLAlchemy 2 async + Alembic · Poetry + FastAPI + SQLModel · pip + Django REST | **uv + FastAPI + SQLAlchemy 2 async + Alembic** (operator) | Market standard for modern Python APIs; async + explicit transactions and row locks are needed to test concurrency. |
| DB in tests | Testcontainers · compose services · SQLite in memory | **Testcontainers** (operator) | Same Postgres locally and in CI, isolated per session; SQLite would fake locks and concurrency. |
| Advanced techniques | Hypothesis + Schemathesis · mutmut · Toxiproxy · OWASP ZAP | **Hypothesis + Schemathesis** (operator) | Strongest differentiator for invariants and API robustness. The others stay out (may be revisited after v1.0). |
| Report | Allure on Pages · pytest-html · both | **Allure on GitHub Pages** (operator) | Consistent with the Appium portfolio; clickable for reviewers. |
| UI | Jinja2 + HTMX · React + Vite | **Jinja2 + HTMX** (operator) | Keeps the repo 100% Python. |
| Pact topology | antifraud microservice · UI consumer · Python SDK consumer | **Antifraud microservice** (operator) | The real-world Pact scenario: service-to-service, both sides in Python. |
| Gates | strict · moderate · minimal | **Strict**: ruff + mypy strict + coverage ≥ 90% + pre-commit (operator) | Matches the "advanced" goal. |
| Multi-currency | last release · from v0.1 · never | **Last release (v1.0)** (operator) | Simple base, strong ending. |

## 5. Release plan (operator)

Each release = a GitHub tag `vX.Y.0` with green CI and a published Allure report.

| Release | Theme | Scope |
|---|---|---|
| v0.1 | Foundation | §6 below |
| v0.2 | Safe money | mandatory `Idempotency-Key`; concurrent transfers serialized with `SELECT … FOR UPDATE` (rows locked in a fixed order to avoid deadlocks); daily transfer limit; Hypothesis `RuleBasedStateMachine` proving conservation and non-negative balances; asyncio race tests |
| v0.3 | Robust API | Schemathesis against the OpenAPI schema in CI; every error response validated against the problem-details schema; authorization (BOLA) tests; Postman collection run by Newman as smoke |
| v0.4 | Microservices | antifraud FastAPI service consulted before each transfer; Pact consumer (wallet) + provider verification (antifraud) in CI; antifraud timeout/outage → transfer refused (fail closed) |
| v0.5 | UI | Jinja2 + HTMX screens (login, balance, deposit, transfer, statement) with stable test ids; Playwright for Python on Chromium, Firefox, WebKit; axe-core; visual snapshots on one fixed platform (Linux CI) |
| v0.6 | Performance | Locust profile with a p95 gate; final `docs/test-strategy.md`; bug-report Issue template with real findings |
| v1.0 | Multi-currency | per-currency wallets, FX rates, explicit rounding policy proven with Hypothesis; release `v1.0.0` |

Later releases get their own short design doc before their plan; this doc fixes only their scope.

## 6. v0.1 Foundation — detailed design

### 6.1 Domain rules

**Money (builder call):** integer **cents** everywhere (`int` in Python, `BIGINT` in Postgres); the API takes and returns `amount_cents`. Floats and `Decimal` never appear in the money path. Currency is implicit BRL until v1.0.

**Users and auth (operator: access + refresh)**
- Signup: `name` (1–80 chars, trimmed; builder call), `email` (valid format, normalized: trimmed, lowercased, unique), `password` (8–128 chars), optional `alias`.
- Passwords hashed with **Argon2id** (builder call).
- Login returns an **access token** (JWT, HS256, 15 min, `sub` = user id) and a **refresh token** (opaque random 256-bit string, 7 days; only its SHA-256 hash is stored).
- The refresh token travels in the JSON body (`{"refresh_token": …}`) of `/refresh` and `/logout` (builder call; no cookies until the UI in v0.5).
- Refresh **rotates**: the used refresh token is revoked and a new pair is issued. **Reuse detection (builder call):** presenting an already-rotated refresh token revokes the whole token family (all descendants) and returns 401.
- Logout revokes the presented refresh token. Access tokens are stateless and simply expire.
- Login failures return the same 401 for unknown email and wrong password (no user enumeration).

**Pix-style keys (operator)**
- Every user has the email key automatically. An optional **alias** key: 3–30 chars, `[a-z0-9._]`, normalized (trimmed, lowercased), unique across all keys, cannot look like an email.
- A transfer targets a key; lookup is by normalized value. A key lookup endpoint returns only the display name and masked email (`k***@example.com`) for confirmation — never the user id or balance (builder call).

**Wallet**
- One wallet per user, created at signup with balance 0.
- Balance is stored on the wallet row **and** every movement is a ledger entry; the invariant `wallet.balance_cents == sum(entries.amount_cents)` is tested (builder call). A DB `CHECK (balance_cents >= 0)` is the last-resort guard from v0.1.

**Deposit (operator: simulated, with limits)**
- `amount_cents` integer, **100 ≤ amount ≤ 1_000_000** (R$ 1,00 to R$ 10.000,00), inclusive bounds. Creates one `deposit` entry (+amount).

**Transfer**
- `to_key`, `amount_cents` (integer ≥ 1), optional `description` (≤ 140 chars).
- Refused when: amount ≤ 0 or not an integer → 422; target key not found → 404; target is the sender → 422 (`self_transfer`); insufficient balance → 422 (`insufficient_funds`).
- On success, one DB transaction writes a `transfer_out` entry (−amount) on the sender, a `transfer_in` entry (+amount) on the receiver, updates both balances and the `transfers` row. Status in v0.1: `completed` only.
- Concurrency guarantee in v0.1 = one transaction + the `CHECK` constraint; the race-safety proof (locks, parallel tests) is v0.2's job. A v0.1 race may surface as a 409/500 but can never make a balance negative.

**Statement (operator: cursor pagination)**
- Lists the caller's ledger entries, newest first, ordered by `(created_at DESC, id DESC)`.
- `limit` default 20, range 1–100; `cursor` is an opaque URL-safe base64 of the last `(created_at, id)`; response has `items` and `next_cursor` (null at the end).
- Each item: `id`, `type`, `amount_cents` (signed), `created_at`, `description`, and for transfers the counterparty's name and masked key (builder call).
- Stable under inserts: entries created after the first page never duplicate or skip items on later pages (this is a named test).
- Entries are immutable: no update/delete route exists, and the DB role used by the app has no `UPDATE`/`DELETE` on `ledger_entries` — migrations run as the owner role, the app connects as a restricted role (builder call).

### 6.2 Errors (builder call: moved forward from v0.3)
All errors use **RFC 9457 problem details** (`application/problem+json`) from v0.1, with an extra `code` field (`insufficient_funds`, `self_transfer`, `key_not_found`, `invalid_credentials`, `token_reused`, `validation_error`…). Adopting it in v0.3 would break the v0.1 contract; v0.3 keeps the fuzzing and the schema validation of every error.

### 6.3 API (v1 prefix)

| Method | Route | Auth | Purpose |
|---|---|---|---|
| POST | `/v1/auth/signup` | — | create user + wallet + keys |
| POST | `/v1/auth/login` | — | access + refresh |
| POST | `/v1/auth/refresh` | refresh | rotate |
| POST | `/v1/auth/logout` | refresh | revoke |
| GET | `/v1/me` | access | profile + keys |
| GET | `/v1/wallet` | access | balance |
| POST | `/v1/wallet/deposits` | access | deposit |
| GET | `/v1/keys/{key}` | access | confirm a target key (masked) |
| POST | `/v1/transfers` | access | transfer |
| GET | `/v1/wallet/statement` | access | cursor-paginated entries |
| GET | `/health` | — | liveness (DB ping) |

OpenAPI at `/openapi.json` is part of the contract (Schemathesis reads it in v0.3).

### 6.4 Data model
`users` (id UUID, name, email unique, password_hash, created_at) · `keys` (id, user_id, type `email|alias`, value unique) · `wallets` (id, user_id unique, balance_cents BIGINT CHECK ≥ 0) · `ledger_entries` (id, wallet_id, type `deposit|transfer_in|transfer_out`, amount_cents signed, transfer_id null, created_at) · `transfers` (id, from_wallet, to_wallet, amount_cents > 0, description, status, created_at) · `refresh_tokens` (id, user_id, family_id, token_hash unique, parent_id, revoked_at, expires_at). Schema only through Alembic migrations.

### 6.5 Code layout (builder call)
```text
src/wallet/            # FastAPI app: api/ (routers) → services/ → repositories/ ; core/ (config, security, money) ; models/ (SQLAlchemy) ; schemas/ (Pydantic)
migrations/            # Alembic
tests/unit/            # pure logic, no DB (money, keys normalization, cursor codec, token rules)
tests/integration/     # repositories + services against Testcontainers Postgres
tests/api/             # HTTP via httpx.AsyncClient against the app, real DB
tests/conftest.py      # Postgres container (session scope), migrations once, per-test transaction rollback or truncation
tests/factories.py     # data builders (users, deposits, transfers)
docs/test-strategy.md  # draft in v0.1
```

### 6.6 Testing approach in v0.1
- **Test-first** (`[R-TDD]`), boundary-value analysis on every limit (deposit 99/100/1_000_000/1_000_001, alias 2/3/30/31, password 7/8/128/129, limit 0/1/100/101).
- Isolation: one Postgres container per test session; each test runs in its own transaction rolled back at the end, except tests that need committed data across connections (they truncate) — builder call.
- Markers: `unit`, `integration`, `api`; `wip` for isolation (never committed).
- Named examples the suite must contain: token reuse revokes the family; statement stable under concurrent inserts; balance equals ledger sum after a mixed sequence; masked key lookup leaks no id/balance; identical 401 for unknown email and wrong password.

### 6.7 Quality gates and CI (operator: strict)
- `ruff check`, `ruff format --check`, `mypy --strict` on `src/` and `tests/`, `pytest --cov=src --cov-branch --cov-fail-under=90`, all wired into **pre-commit** and into **GitHub Actions** (ubuntu runner, Docker available for Testcontainers).
- CI publishes **Allure** (`allure-pytest`) to **GitHub Pages** on `main`, keeping history.
- Docker: multi-stage `Dockerfile` for the API; `docker-compose.yml` with `api` + `postgres` for manual runs (`alembic upgrade head` on start).
- Version in `pyproject.toml`, bumped per release (`[R-VERSION]`); tag `v0.1.0` when P1-01 closes.

### 6.8 Docs in v0.1
- README per `[R-README]` (badges, executive summary with measured facts, test distribution, getting started in ≤ 3 commands).
- `docs/test-strategy.md` draft: scope, risks ranked (money loss, duplication, auth bypass, data leak), test pyramid for this repo, entry/exit criteria per release.

## 7. Left to the builder
- Exact library choices inside the stack (e.g. `pyjwt` vs `python-jose`, `pwdlib` vs `argon2-cffi`, `testcontainers[postgres]` version), as long as they are maintained and typed.
- Exact per-test isolation mechanics (§6.6) if the rollback approach conflicts with async sessions — the rule is "no test sees another test's data".
- Fixture and factory design, file names inside the layout above.
- Allure history mechanics on Pages.
