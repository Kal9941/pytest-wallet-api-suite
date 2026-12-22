# 💸 pytest Wallet API Suite — Wallet & Transfers API with a Test-First Python Suite

[![CI](https://img.shields.io/github/actions/workflow/status/Kal9941/pytest-wallet-api-suite/ci.yml?branch=main&label=CI&logo=github&style=for-the-badge)](https://github.com/Kal9941/pytest-wallet-api-suite/actions/workflows/ci.yml)
![pytest](https://img.shields.io/badge/pytest-8-0A9EDC?style=for-the-badge&logo=pytest&logoColor=white)
![Python](https://img.shields.io/badge/Python-3.13-3776AB?style=for-the-badge&logo=python&logoColor=white)
![Testcontainers](https://img.shields.io/badge/Testcontainers-PostgreSQL%2017-2496ED?style=for-the-badge&logo=docker&logoColor=white)
[![Allure Report](https://img.shields.io/badge/Allure-live%20report-FF6A00?style=for-the-badge)](https://kal9941.github.io/pytest-wallet-api-suite/)
[![AI Governance](https://img.shields.io/badge/AI%20Governance-ACF-blueviolet?style=for-the-badge)](#-ai-agent-governance-agents)

> **181 tests · 268 executions** · a wallet & transfers REST API (FastAPI + PostgreSQL 17) built in this repo · release **v0.3.0** of a basic → advanced plan: every database test runs on a real PostgreSQL through Testcontainers, never a mock; money moves exactly once under retries and parallel requests; the API is fuzzed against its own OpenAPI schema · [live Allure report](https://kal9941.github.io/pytest-wallet-api-suite/).

---

## ⚡ Executive Summary

| Capability | Implementation | Result |
| :--- | :--- | :--- |
| **Real database in every DB test** | Testcontainers starts `postgres:17-alpine` once per session, migrates with Alembic, truncates after each test | 0 database mocks; local and CI run the same container |
| **Money cannot be created or lost** | atomic `UPDATE … RETURNING`, `balance_cents >= 0` CHECK, invariant query after mixed sequences | `balance == SUM(ledger)` for every wallet and `total money == total deposits` asserted from the database |
| **Exactly-once money movement** | mandatory `Idempotency-Key` on deposits and transfers: reserve the key, then store the answer in the same transaction as the money | a retry replays the same bytes (refusals included) with `Idempotent-Replayed: true`; the same key in flight → 409; 20 parallel retries → 1 debit; a request that outlives its 30 s lease is fenced out and rolled back |
| **Race safety** | both wallets locked `FOR UPDATE` in id order; balance and daily limit decided under the lock | 50 crossed A↔B transfers: 0 deadlocks; 20 parallel overdrafts: exactly 10 succeed; 10 parallel R$ 1.000 transfers: exactly 5 pass the R$ 5.000 daily limit |
| **Property-based proof** | Hypothesis `RuleBasedStateMachine` over the real API: random deposits, transfers, retries and clock jumps | after every step: no negative balance, total money == total deposits, `balance == SUM(ledger)`, day totals ≤ limit; mutants without the limit or the replay are caught |
| **Ledger is append-only for the app** | the app connects as `wallet_app`, granted `SELECT, INSERT` only on `ledger_entries` | `UPDATE`/`DELETE` by the app fail with `permission denied` (tested) |
| **Session security** | Argon2id passwords, 15-min JWT, rotating refresh tokens with reuse detection | reusing a rotated token revokes its whole family (other sessions untouched); forged, expired and `alg:none` tokens → 401 |
| **Strict inputs** | Pydantic `StrictInt` amounts, boundary values on every limit | `10.5`, `100.0`, `"100"`, `true`, `2^63`, NUL characters and out-of-range cursors rejected with 422 instead of coerced or crashing |
| **Object-level authorization (BOLA)** | receipt route filtered by ownership in SQL; matrix of 3 users × 4 transfers | only the two parties read a receipt; a stranger gets the same bytes as for a missing id; removing the filter fails the tests |
| **Abuse limits** | counters in PostgreSQL, one atomic upsert per attempt | 20 parallel password guesses: exactly 5 checked, 15 answered 429; 30 key lookups per minute, transfers included |
| **Contract fuzzing** | Schemathesis inside pytest, stateless and over OpenAPI links | 12 of 12 operations fuzzed in every run; undeclaring one status code fails it |
| **Stable pagination** | keyset cursor on `(created_at, id)` | 25 entries paged while 3 new ones arrive: 25 seen, 0 duplicated, 0 skipped |
| **Errors as a contract** | RFC 9457 `application/problem+json` with a stable `code` on every error, unexpected ones included | 16 domain codes plus `validation_error`, 400, 404, 405 and `internal_error` (no internal details leaked) in the same shape |
| **Quality gates** | ruff, ruff format, mypy `--strict` (src + tests + migrations), branch coverage gate 90% | 98.73% branch coverage at v0.3.0 |

---

## 🔍 Code Tour

* **[tests/conftest.py](tests/conftest.py):** the Testcontainers harness — one Postgres per session, the restricted role, Alembic to head, cleanup after each DB test.
* **[tests/factories.py](tests/factories.py):** data builders that go through the public API (`user`, `deposit`, `transfer`), so tests never depend on fixed records.
* **[tests/integration/test_ledger_invariant.py](tests/integration/test_ledger_invariant.py):** conservation of money checked straight from the database after mixed deposits and transfers.
* **[tests/property/test_money_machine.py](tests/property/test_money_machine.py):** the Hypothesis state machine that drives the async API from a sync runner and checks money conservation after every random step.
* **[tests/api/test_concurrency.py](tests/api/test_concurrency.py):** real parallel requests (`asyncio.gather`) asserting invariants and counts, never which request won.
* **[tests/api/test_authorization.py](tests/api/test_authorization.py):** BOLA tests: who can open which receipt, and what a stranger sees.
* **[tests/fuzz/test_stateful.py](tests/fuzz/test_stateful.py):** Schemathesis workflows that follow the OpenAPI links from a transfer to its receipt.
* **[postman/wallet-smoke.postman_collection.json](postman/wallet-smoke.postman_collection.json):** black-box smoke of the Docker image, run by Newman.
* **[src/wallet/api/idempotency.py](src/wallet/api/idempotency.py):** the exactly-once wrapper: reserve the key, run the money operation, store the answer in the same transaction.
* **[tests/api/test_refresh.py](tests/api/test_refresh.py):** refresh rotation, reuse detection and family revocation.
* **[tests/api/test_statement.py](tests/api/test_statement.py):** cursor pagination that stays correct while new entries arrive.
* **[src/wallet/services/transfers.py](src/wallet/services/transfers.py):** ordered row locks, then balance and São Paulo daily-limit checks under the lock, then the double ledger write.
* **[src/wallet/api/errors.py](src/wallet/api/errors.py):** RFC 9457 problem details for every error.
* **[migrations/versions/0001_initial_schema.py](migrations/versions/0001_initial_schema.py):** schema, CHECK constraints and the least-privilege grants.

---

## 🏗️ Architecture

```mermaid
graph TD
    subgraph "Wallet API (FastAPI)"
        R[routers /v1] --> S[services]
        S --> RP[repositories]
        R --> E[RFC 9457 errors]
    end
    RP -->|asyncpg, role wallet_app| PG[(PostgreSQL 17)]
    MIG[Alembic, owner role] --> PG

    subgraph "pytest suite"
        U[unit: rules, codec, JWT] -.-> S
        A[api: httpx ASGITransport] --> R
        I[integration: constraints, grants, invariants] --> PG
        F[fuzz: Schemathesis] --> R
        TC[Testcontainers] -->|starts + migrates| PG
    end
```

---

## 🧪 Test Distribution

| Layer | File | Tests |
| :--- | :--- | ---: |
| Unit | `test_config.py` · `test_money.py` · `test_keys.py` · `test_cursor.py` · `test_security.py` · `test_clock.py` · `test_retryable.py` · `test_rate_limit.py` | 26 |
| Integration | `test_schema.py` · `test_ledger_invariant.py` · `test_idempotency_service.py` · `test_migrations.py` · `test_rate_limit_service.py` | 21 |
| API | `test_signup.py` (7) · `test_login.py` (3) · `test_refresh.py` (7) · `test_me.py` (6) · `test_errors.py` (6) | 29 |
| API | `test_deposits.py` (6) · `test_keys.py` (6) · `test_transfers.py` (12) · `test_statement.py` (13) · `test_receipt.py` (3) | 40 |
| API | `test_idempotency_deposits.py` (12) · `test_idempotency_transfers.py` (7) · `test_daily_limit.py` (6) · `test_concurrency.py` (5) | 30 |
| API | `test_authorization.py` (6) · `test_rate_limits.py` (12) | 18 |
| API | `test_health.py` (2) · `test_openapi.py` (12) | 14 |
| Property | `test_money_machine.py` (Hypothesis stateful) | 1 |
| Fuzz | `test_schema.py` · `test_stateful.py` (Schemathesis) | 2 |
| **Total** | | **181** |

181 test functions run as 268 cases (parametrized boundaries and input classes; each fuzz test counts once and sends hundreds of generated requests); the state machine alone runs 25 random sequences of up to 30 steps in CI. The ranked risks behind them are in [docs/test-strategy.md](docs/test-strategy.md).

---

## ⚙️ Getting Started

Requirements: [uv](https://docs.astral.sh/uv/) and Docker running.

```bash
uv sync                       # Python 3.13 + dependencies
uv run pytest                 # full suite (starts PostgreSQL in a container)
docker compose up --build     # API on http://localhost:8000 (OpenAPI at /docs)
```

Black-box smoke against the running stack: `npx newman@6 run postman/wallet-smoke.postman_collection.json -e postman/local.postman_environment.json`.

One test: `uv run pytest tests/api/test_transfers.py::test_transfer_moves_money_between_wallets`.

---

## 🔄 CI/CD

[`.github/workflows/ci.yml`](.github/workflows/ci.yml) runs on every push and pull request:

| Job | What it checks |
| :--- | :--- |
| Lint, format, types, docs | ruff, ruff format, mypy `--strict`, ACF docs lint |
| pytest | full suite on Testcontainers PostgreSQL with the 90% branch-coverage gate, JUnit + Allure results |
| Docker | builds the image, starts the compose stack, checks `/health`, runs the Newman smoke (33 assertions) with a JUnit report |
| Allure (on `main`) | publishes the report with history to [GitHub Pages](https://kal9941.github.io/pytest-wallet-api-suite/) |

---

## 🤖 AI Agent Governance (`.agents/`)

AI coding agents work on this repository under the [Agents Context Framework](https://github.com/Kal9941/agents-context-framework) (DEV profile, test-first on every change): rules, system facts, backlog and history live in four files, each split into a hot part read at every session start and a cold part opened on demand.

| File | Holds |
| :--- | :--- |
| [`AGENTS.md`](.agents/AGENTS.md) | operating rules with stable anchors (`[R-*]`): test-first, quality gates, contracts, the README standard |
| [`PROJECT_CONTEXT.md`](.agents/PROJECT_CONTEXT.md) | architecture, business rules, API contracts and the canonical test inventory |
| [`ROADMAP.md`](.agents/ROADMAP.md) | release backlog (v0.1 → v1.0) and session coordination |
| [`LOGS.md`](.agents/LOGS.md) | what was validated and delivered |

Session skills in `.agents/skills/`: `init-project-context`, `update-context`, `pre-commit`. `node .agents/lint-agents.js` checks the structure in CI.

---

## 🔮 Roadmap

| Release | Theme |
| :--- | :--- |
| **v0.1** ✅ | Foundation: auth, deposits, keys, transfers, statement, Testcontainers, gates, CI |
| **v0.2** ✅ | Safe money: `Idempotency-Key`, row locks, São Paulo daily limit, parallel transfers, Hypothesis stateful testing |
| **v0.3** ✅ | Robust API: Schemathesis fuzzing, authorization (BOLA) tests, rate limits, Newman smoke |
| v0.4 | Microservices: antifraud service, Pact consumer/provider, fail-closed on outage |
| v0.5 | UI: Jinja2 + HTMX, Playwright for Python, axe-core, visual snapshots |
| v0.6 | Performance: Locust with a p95 gate, final test strategy |
| v1.0 | Multi-currency with rounding proven by property-based tests |

---

## 👤 Author

**Klismam Monteiro** — QA Automation Engineer
* **LinkedIn:** [klismam-monteiro](https://www.linkedin.com/in/klismam-monteiro-17bb37201)
* **GitHub:** [@Kal9941](https://github.com/Kal9941)
* **Email:** [klismammonteiro1994@gmail.com](mailto:klismammonteiro1994@gmail.com)

**License:** distributed under the MIT License — see [LICENSE](LICENSE).
