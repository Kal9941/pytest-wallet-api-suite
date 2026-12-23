# PROJECT_CONTEXT.md — Master Architecture and Domain Context · pytest-wallet-api-suite

> **Updated:** 2026-12-23 · Working rules: `AGENTS.md` · Status and backlog: `ROADMAP.md` · History: `LOGS.md`.
> **How to read:** hot up to `<!-- end-hot -->` (§1–§5) plus §10.0 `[HOT]`; the rest is cold, opened on demand through the **Map** below. Numbering preserved.

## Reading map (on demand)
> **Hot** = §1–§5 + §10.0 (index, `[HOT]`). **Cold** = §6–§9 and §10.1+; open with `Grep` (route, identifier, name, tag).

| Section (cold) | What it answers | Read when |
|---|---|---|
| §6 Business rules | domain rules, states, transitions | the task touches that rule; before stating the expected behavior |
| §7 Permissions and access | who can do what, by scope | a task/test ties a permission to a behavior |
| §8 Contracts per route / interface | measured status, fields, errors | **always** before writing against a route/interface: `Grep` the route |
| §9 Money and idempotency | cents arithmetic, `Idempotency-Key` semantics, concurrent transfers | the task touches Money and idempotency |
| §10.1+ Inventory | each test with its location and what it does | duplicates before creating; impact of an issue/PR; locating by symptom |

---

## 1. Overview and Canonical Count
Two services in one repo (uv workspace): `wallet-service` (wallet & transfers API, FastAPI + PostgreSQL 17) and `antifraud-service` (stateless rules, FastAPI), with their test-first pytest suites. Purpose: a public portfolio repo covering pytest, Docker, Testcontainers, Pact, Newman, Playwright a11y/visual and a written test strategy, basic → advanced across releases. **Status:** v0.6.1 (design `docs/superpowers/specs/2026-12-21-wallet-api-design.md`, v0.4 in `2026-12-21-v0.4-microservices-design.md`, v0.5 in `2026-12-22-v0.5-ui-design.md`, v0.6 in `2026-12-23-v0.6-performance-design.md`).

| Test file / group | Qty | Scope | Notes |
|---|---|---|---|
| `services/wallet/tests/unit` | 39 | pure rules, codec, JWT, Argon2id, settings, service isolation | no DB |
| `services/wallet/tests/integration` | 32 | constraints, grants, migrations, ledger, rate-limit counter; antifraud client failures | Testcontainers; real local HTTP server |
| `services/wallet/tests/api` | 152 | every route over HTTP, BOLA, limits, OpenAPI, antifraud denial/outage | Testcontainers, `FakeAntifraud` |
| `services/wallet/tests/web` | 69 | the HTML routes over HTTP: session, origin check, CSP, forms, one-time keys | Testcontainers, `FakeAntifraud` |
| `services/wallet/tests/ui` | 28 | journeys 21 on 3 browsers, axe-core 1 (12 screens × 2 sizes), visual 6 (14 baselines) | Playwright, own process (not in `testpaths`) |
| `services/wallet/tests/contract` | 1 | Pact consumer | writes `pacts/wallet-antifraud.json` |
| `services/wallet/tests/property` | 1 | Hypothesis state machine over the real API | Testcontainers |
| `services/wallet/tests/fuzz` | 2 | Schemathesis: every operation, and OpenAPI links | Testcontainers, own app instance |
| `services/antifraud/tests` | 9 | rules 1, isolation 1, API 6, Pact provider 1 | needs the pact file |
| `performance/tests` | 14 | p95 gate 6, money check 8 | pure functions; the load itself is not counted |
| Subtotal unit | 55 | wallet 39 + antifraud 2 (rules, isolation) + performance 14 | |
| Subtotal integration | 32 | wallet | |
| Subtotal API | 158 | wallet 152 + antifraud 6 | |
| Subtotal web | 69 | wallet | |
| Subtotal contract | 2 | Pact consumer 1 + provider 1 | |
| Subtotal property | 1 | wallet | |
| Subtotal fuzz | 2 | wallet | |
| Subtotal UI journeys | 21 | wallet | |
| Subtotal accessibility | 1 | wallet | |
| Subtotal visual | 6 | wallet | |
| **Total** | **347** | 676 executions (wallet 324/631, antifraud 9/26, performance 14/19) | branch coverage: wallet 98.84%, antifraud 100% <!-- R-COUNT --> |

Current state of exceptions (disabled, pending validation): see `ROADMAP.md` §1. History: `LOGS.md` §1.

---

## 2. Technology Stack
- Decided 2026-12-21 (operator): Python 3.13 + **uv** · **FastAPI** + **SQLAlchemy 2 async** + **Alembic** + **PostgreSQL 17** · UI **Jinja2 + HTMX** · antifraud microservice (FastAPI).
- Tests: **pytest** + httpx + **Testcontainers** · **Hypothesis** + **Schemathesis** · **Pact** (pact-python) + **Postman/Newman** · **Playwright for Python** + axe-core + visual snapshots · **Locust** 2.48 (dev group only).
- Gates: ruff (lint + format) + mypy strict + pytest-cov ≥ 90% + pre-commit · CI: GitHub Actions · report: **Allure** on GitHub Pages.

---

## 3. Directory Structure
```text
pyproject.toml, uv.lock  # uv workspace: members, dev tools, shared ruff/mypy settings
services/wallet/         # src/wallet: api/ → services/ → repositories/ · clients/ (antifraud) · core/ · db/ · schemas/
                         # migrations/ (0001 … 0004) · scripts/db/ (app role) · tests/ (unit, integration, api, web, contract, property, fuzz, ui)
                         # src/wallet/web/: HTML routes, templates/, static/ (CSS, app.js, vendored HTMX and font)
services/antifraud/      # src/antifraud: main, rules, schemas · tests/
pacts/                   # generated by the wallet's contract test, git-ignored
postman/                 # Newman smoke collection + local environment
performance/             # locustfile.py, gate.py, limits.py, money.py · tests/ · results/ (git-ignored)
docs/                    # test-strategy.md · superpowers/ (specs, plans)
.github/workflows/       # ci.yml (quality, wallet → antifraud, ui × 3 browsers, visual, docker + Newman, performance, Allure report)
```

---

## 4. Environment Variables and Configuration
- `DATABASE_URL` (app, role `wallet_app`), `MIGRATIONS_DATABASE_URL` (owner), `JWT_SECRET` (≥ 32 chars), `ANTIFRAUD_URL` (required, http/https), optional `ANTIFRAUD_TIMEOUT_SECONDS` (2; above 0, below the lease), optional `ACCESS_TOKEN_TTL_SECONDS` (900), `REFRESH_TOKEN_TTL_SECONDS` (604800), `DAILY_TRANSFER_LIMIT_CENTS` (500000), `IDEMPOTENCY_LEASE_SECONDS` (30), `IDEMPOTENCY_TTL_HOURS` (24), `LOGIN_RATE_LIMIT` (5), `LOGIN_RATE_WINDOW_SECONDS` (900), `SIGNUP_RATE_LIMIT` (30), `SIGNUP_RATE_WINDOW_SECONDS` (3600), `LOOKUP_RATE_LIMIT` (30), `LOOKUP_RATE_WINDOW_SECONDS` (60), `SESSION_COOKIE_SECURE` (true; Compose sets false because it serves plain HTTP); tests: `HYPOTHESIS_PROFILE` (`dev`/`ci`) — git-ignored `.env`, template `.env.example`. Compose: `OWNER_DB_PASSWORD`, `APP_DB_PASSWORD` with dev-only defaults.

---

## 5. Architecture
- FastAPI `create_app(settings)` (engine created in the factory: `httpx.ASGITransport` skips lifespan) → services (one transaction per request) → repositories (SQLAlchemy 2 async, asyncpg) → PostgreSQL 17. Tests: Testcontainers Postgres per session, truncate after each DB test. `wallet.clients.antifraud.HttpAntifraud` (in `app.state.antifraud`) calls antifraud before the wallet locks, with no transaction open. The services never import each other; the Pact file is the only link. UI: `wallet.web` in the same service (Jinja2 + HTMX), calling the same services and the same idempotent runs as `/v1` (`run_transfer`, `run_deposit`); never its own money rules.

---

<!-- end-hot -->

# On-demand sections (cold) — open through the Map; §10.0 is the only hot block below this point

## 6. Business and Domain Rules
### Antifraud
- Denies: account age < 86 400 s and amount > 100 000 (`new_account_high_amount`); first completed transfer to that wallet and amount > 300 000 (`first_transfer_high_amount`). Stateless; the wallet sends only the three facts.
- Fail closed: no connection, 2 s total deadline, status ≠ 200 or a body outside the contract → 503, no automatic retry. The client never sees the reason codes; the wallet logs them at WARNING.
### Wallets and transfers
- Money in integer cents; deposit 100–1 000 000 inclusive; transfer amount 1–2^63−1 (`StrictInt`), description ≤ 140.
- Transfer checks in order: key exists (404 `key_not_found`) → not self (422 `self_transfer`) → antifraud (422 `transfer_denied` / 503 `antifraud_unavailable`; no lock or transaction open) → lock both wallets `FOR UPDATE` in id order → balance (422 `insufficient_funds`) → São Paulo day total + amount ≤ 500 000 (422 `daily_limit_exceeded`) → write; the CHECK stays as last guard. A refusal writes no money rows.
- Every movement is a ledger entry; `wallets.balance_cents == SUM(ledger_entries.amount_cents)` (tested).
- Keys: email key automatic; alias `^[a-z0-9._]{3,30}$`; both normalized (trim + lowercase); lookup returns name + masked email only.
- Rate limits (`services/rate_limit.py`, table `rate_limits`): 5 failed logins per normalized email per 15 min (counted before the password check; success clears; full → 429 even with the right password); 30 key lookups per user per minute, shared by `GET /v1/keys/{key}` and every `POST /v1/transfers` (replays too), counted before the idempotency reservation, so a 429 is never stored; 30 signups per client address per hour (IPv6: per /64), refused or not, counted before the password is hashed. Fixed window from the first hit, injected clock.
- Signup: name 1–80 (trimmed), password 8–128, email unique case-insensitive and NFC-normalized (login matches composed or decomposed accents).
- Text inputs reject NUL (U+0000) with 422 — PostgreSQL text cannot store it.

## 7. Permissions and Access
- Every `/v1` route except signup/login/refresh/logout needs `Authorization: Bearer <access>`; missing/malformed/forged/expired/unknown-user → 401 `unauthorized`.
- A transfer receipt is readable only by its two parties; anyone else gets the same 404 as for a missing id (never 403).
- Pages use the cookie `wallet_session` (HttpOnly, SameSite=Lax, 7 days): a refresh token that the UI never rotates, revoked by logout. `/v1` does not accept it, and the pages do not accept a bearer token. Every POST from a page needs a matching `Origin` (403 otherwise). Without a session: redirect to `/login`.
- DB: `wallet_app` has `SELECT, INSERT` on `ledger_entries`, `SELECT, INSERT, UPDATE` on the other tables (plus `DELETE` on `idempotency_keys` and `rate_limits`); migrations and cleanup run as the owner.

## 8. Contracts per Route / Interface `[ROUTE]`
| `[ROUTE]` | Contract | Source (PR/issue) |
|---|---|---|
| `POST /v1/auth/signup` | 201 `{id,name,email,keys[]}` (`name` 1–80 as sent, then trimmed) · 409 `email_taken`/`alias_taken` · 422 · 429 `rate_limited` + `Retry-After` | P1-01 |
| `POST /v1/auth/login` | 200 `{access_token,refresh_token,token_type,expires_in:900}` · 401 `invalid_credentials` (same body for unknown email) · 429 `rate_limited` + `Retry-After` | P1-01 |
| `POST /v1/auth/refresh` | 200 new pair, old revoked · 401 `invalid_refresh_token` · 401 `token_reused` (family revoked) | P1-01 |
| `POST /v1/auth/logout` | 204 · 401 `invalid_refresh_token` · 401 `token_reused` for an already-rotated token (family revoked) | P1-01, P1-02 |
| `GET /v1/me` | 200 profile + keys (email first) | P1-01 |
| `GET /v1/wallet` | 200 `{balance_cents}` | P1-01 |
| `POST /v1/wallet/deposits` | header `Idempotency-Key` required · 201 `{entry_id,balance_cents}` · 422 · replay 201 + `Idempotent-Replayed: true` · 409 `idempotency_in_progress` · 422 `idempotency_key_reused` | P1-01, P1-02 |
| `GET /v1/keys/{key}` | 200 `{name,masked_email}` · 404 `key_not_found` · 429 `rate_limited` | P1-01 |
| `POST /v1/transfers` | header `Idempotency-Key` required · 201 `{id,amount_cents,to{name,masked_email},balance_cents,status:"completed",created_at}` · 404/422 (`daily_limit_exceeded`, `transfer_denied` included; the stored ones are replayed with `Idempotent-Replayed: true` too) · replays and 409 as deposits · 409 `concurrent_update` · 429 `rate_limited` · 503 `antifraud_unavailable` + `Retry-After: 5` | P1-01, P1-02, P1-03, P1-04 |
| `GET /v1/transfers/{transfer_id}` | 200 `{id,amount_cents,description,status,created_at,direction:sent\|received,from{name,masked_email},to{…}}` · 404 `transfer_not_found` · 422 malformed UUID | P1-03 |
| `GET /v1/wallet/statement` | 200 `{items[{id,type,amount_cents,created_at,description,transfer_id,counterparty}],next_cursor}` (`transfer_id` null on deposits); `limit` 1–100 (20); 422 `invalid_cursor` | P1-01 |
| `GET /health` | 200 `{status:ok,database:ok}` · 503 `{status:degraded,database:unreachable}` | P1-01 |
| pages `GET /`, `/login`, `/signup`, `/transfer`, `/receipts/{id}` | HTML, outside OpenAPI, `Cache-Control: no-store`, CSP without inline code; a foreign, missing or malformed receipt id → the same 404 page | P1-05 |
| forms `POST /login`, `/signup`, `/logout`, `/deposits`, `/transfer/review`, `/transfer` · `GET /statement` | HTMX fragments; the status is the one of the matching refusal; the key travels in the form as `idempotency_key`; success of a transfer → `HX-Redirect` to the receipt; deliberate answers of the money forms carry `Wallet-Answer: 1`, and `app.js` treats any other as "could not confirm", keeping the key; a form that cannot be parsed → 400 page; `GET /statement` without a usable answer → `app.js` puts the statement error row in place of "Load older" | P1-05, v0.5.1 |
| antifraud `POST /v1/assessments` | strict `{amount_cents≥1,account_age_seconds≥0,first_transfer_to_recipient}`, extra fields refused · 200 `{decision:approved\|denied,reasons[]}` · 422 `validation_error` (`application/problem+json`, declared in its OpenAPI); internal, contract in Pact | P1-04 |
| antifraud `GET /health` | 200 `{status:ok}` | P1-04 |
| every error | RFC 9457 `application/problem+json` `{type,title,status,detail,code[,errors]}`; unexpected → 500 `internal_error`, logged, no internals; body that cannot be parsed (e.g. invalid UTF-8) → 400 `bad_request`; 405 keeps `Allow`; all declared in OpenAPI (`api/openapi.py`) | P1-01, P1-03 |

## 9. Money and idempotency
- `Idempotency-Key` `^[A-Za-z0-9_-]{8,64}$`, unique per user; fingerprint = SHA-256 of method + path + canonical validated body. Reserve in its own transaction (lease 30 s, TTL 24 h); the answer (success or AppError refusal) is stored with the money as JSON text (byte-identical replays, migration 0003); if storing a refusal fails, the refusal is still answered and logged; unexpected errors and `AppError.stored = False` (`antifraud_unavailable`) release the key, so the same key runs again; a token whose user was deleted → 401 at reservation. OpenAPI declares the 409/422 codes and the `Idempotent-Replayed` header. Stale lease or expired key (`expires_at <= now`) → taken over with a new `lease_id` (fencing token); `complete`/`release` require the current lease, so a request that outlived its lease rolls its money back and answers 409.
- Transfers lock both wallets in id order (`populate_existing`, so checks read the locked row); daily limit 500 000 cents per sender per `America/Sao_Paulo` day, stored as `transfers.business_date` from the injected clock (`app.state.clock`).
- In the pages: each review or deposit form makes one key. An uncertain or temporary outcome keeps it (sending again pays once); a refusal discards it, because a refusal is stored in the key. Amounts are typed as `1.234,56` and parsed without floats (`web/money.py`).
- Proofs: `services/wallet/tests/api/test_concurrency.py` (parallel requests) and `services/wallet/tests/property/test_money_machine.py` (Hypothesis).

## 10. Canonical Inventory of tests
> **How to use:** Grep by route, PR, name or tag — the §10.0 index says where it is; each §10.x row has the location (`L:` checked by Grep), the name and what it does/validates. Sync: `AGENTS.md` `[R-SYNC]`.

### 10.0 Index `[HOT]`
| File · group | Identifiers | Qty | Area | Routes · PR |
|---|---|---|---|---|
| `services/wallet/tests/api/test_antifraud.py` | api | 11 | antifraud | v0.4 |
| `services/wallet/tests/api/test_authorization.py` | api | 6 | authorization | v0.3 |
| `services/wallet/tests/api/test_concurrency.py` | api | 5 | concurrency | v0.2 |
| `services/wallet/tests/api/test_daily_limit.py` | api | 6 | daily_limit | v0.2 |
| `services/wallet/tests/api/test_deposits.py` | api | 6 | deposits | v0.1 |
| `services/wallet/tests/api/test_errors.py` | api | 6 | errors | v0.1 |
| `services/wallet/tests/api/test_health.py` | api | 2 | health | v0.1 |
| `services/wallet/tests/api/test_idempotency_deposits.py` | api | 12 | idempotency_deposits | v0.2 |
| `services/wallet/tests/api/test_idempotency_transfers.py` | api | 7 | idempotency_transfers | v0.2 |
| `services/wallet/tests/api/test_keys.py` | api | 6 | keys | v0.1 |
| `services/wallet/tests/api/test_login.py` | api | 3 | login | v0.1 |
| `services/wallet/tests/api/test_login_load.py` | api | 2 | login_load | v0.6 |
| `services/wallet/tests/api/test_me.py` | api | 6 | me | v0.1 |
| `services/wallet/tests/api/test_openapi.py` | api | 16 | openapi | v0.1 |
| `services/wallet/tests/api/test_rate_limits.py` | api | 15 | rate_limits | v0.3 |
| `services/wallet/tests/api/test_receipt.py` | api | 3 | receipt | v0.3 |
| `services/wallet/tests/api/test_refresh.py` | api | 7 | refresh | v0.1 |
| `services/wallet/tests/api/test_signup.py` | api | 8 | signup | v0.1 |
| `services/wallet/tests/api/test_statement.py` | api | 13 | statement | v0.1 |
| `services/wallet/tests/api/test_transfers.py` | api | 12 | transfers | v0.1 |
| `services/wallet/tests/contract/test_antifraud_pact.py` | contract | 1 | antifraud_pact | v0.4 |
| `services/wallet/tests/fuzz/test_schema.py` | fuzz | 1 | schema | v0.3 |
| `services/wallet/tests/fuzz/test_stateful.py` | fuzz | 1 | stateful | v0.3 |
| `services/wallet/tests/integration/test_antifraud_client.py` | integration | 11 | antifraud_client | v0.4 |
| `services/wallet/tests/integration/test_idempotency_service.py` | integration | 6 | idempotency_service | v0.2 |
| `services/wallet/tests/integration/test_ledger_invariant.py` | integration | 2 | ledger_invariant | v0.1 |
| `services/wallet/tests/integration/test_migrations.py` | integration | 1 | migrations | v0.2.1 |
| `services/wallet/tests/integration/test_rate_limit_service.py` | integration | 4 | rate_limit_service | v0.3 |
| `services/wallet/tests/integration/test_schema.py` | integration | 8 | schema | v0.1 |
| `services/wallet/tests/property/test_money_machine.py` | property | 1 | money_machine | v0.2 |
| `services/wallet/tests/unit/test_clock.py` | unit | 2 | clock | v0.2 |
| `services/wallet/tests/unit/test_config.py` | unit | 7 | config | v0.1 |
| `services/wallet/tests/unit/test_cursor.py` | unit | 2 | cursor | v0.1 |
| `services/wallet/tests/unit/test_isolation.py` | unit | 1 | isolation | v0.4 |
| `services/wallet/tests/unit/test_keys.py` | unit | 6 | keys | v0.1 |
| `services/wallet/tests/unit/test_money.py` | unit | 1 | money | v0.1 |
| `services/wallet/tests/unit/test_rate_limit.py` | unit | 5 | rate_limit | v0.3 |
| `services/wallet/tests/unit/test_retryable.py` | unit | 2 | retryable | v0.2 |
| `services/wallet/tests/unit/test_security.py` | unit | 6 | security | v0.1 |
| `services/antifraud/tests/test_api.py` | api | 6 | api | v0.4 |
| `services/antifraud/tests/test_isolation.py` | unit | 1 | isolation | v0.4 |
| `services/antifraud/tests/test_pact_provider.py` | contract | 1 | pact_provider | v0.4 |
| `services/antifraud/tests/test_rules.py` | unit | 1 | rules | v0.4 |
| `services/wallet/tests/unit/test_web_dates.py` | unit | 3 | web_dates | v0.5 |
| `services/wallet/tests/unit/test_web_money.py` | unit | 4 | web_money | v0.5 |
| `services/wallet/tests/web/test_deposit.py` | web | 12 | deposit | v0.5 |
| `services/wallet/tests/web/test_home.py` | web | 4 | home | v0.5 |
| `services/wallet/tests/web/test_load_older.py` | web | 3 | load_older | v0.5 |
| `services/wallet/tests/web/test_login.py` | web | 8 | login | v0.5 |
| `services/wallet/tests/web/test_receipt.py` | web | 2 | receipt | v0.5 |
| `services/wallet/tests/web/test_security.py` | web | 10 | security | v0.5 |
| `services/wallet/tests/web/test_session.py` | web | 5 | session | v0.5 |
| `services/wallet/tests/web/test_signup.py` | web | 6 | signup | v0.5 |
| `services/wallet/tests/web/test_transfer.py` | web | 19 | transfer | v0.5 |
| `services/wallet/tests/ui/test_accessibility.py` | ui | 1 | accessibility | v0.5 |
| `services/wallet/tests/ui/test_compare.py` | ui | 5 | compare | v0.5 |
| `services/wallet/tests/ui/test_dialog.py` | ui | 1 | dialog | v0.5 |
| `services/wallet/tests/ui/test_journeys.py` | ui | 5 | journeys | v0.5 |
| `services/wallet/tests/ui/test_phone.py` | ui | 4 | phone | v0.5 |
| `services/wallet/tests/ui/test_resilience.py` | ui | 11 | resilience | v0.5 |
| `services/wallet/tests/ui/test_visual.py` | ui | 1 | visual | v0.5 |
| `performance/tests/test_gate.py` | unit | 6 | gate | v0.6 |
| `performance/tests/test_money.py` | unit | 8 | money | v0.6 |

### 10.1 `services/wallet/tests/api/test_antifraud.py`
| # | Location | Name |
|---|---|---|
| 1 | L:46 | `test_denied_transfer_moves_nothing` |
| 2 | L:60 | `test_denial_reason_reaches_the_operator_log` |
| 3 | L:74 | `test_denial_is_replayed` |
| 4 | L:86 | `test_outage_moves_nothing` |
| 5 | L:98 | `test_same_key_completes_once_after_an_outage` |
| 6 | L:116 | `test_outage_is_answered_even_if_the_key_cannot_be_released` |
| 7 | L:136 | `test_replay_does_not_ask_again` |
| 8 | L:145 | `test_unknown_key_and_self_transfer_are_not_assessed` |
| 9 | L:157 | `test_facts_sent` |
| 10 | L:175 | `test_account_from_the_future_has_age_zero` |
| 11 | L:185 | `test_no_lock_or_transaction_while_waiting` |
### 10.2 `services/wallet/tests/api/test_authorization.py`
| # | Location | Name |
|---|---|---|
| 1 | L:18 | `test_receiver_opens_the_receipt_from_the_statement` |
| 2 | L:31 | `test_other_users_receipt_looks_like_a_missing_one` |
| 3 | L:42 | `test_receipt_requires_a_token` |
| 4 | L:48 | `test_deleted_user_cannot_read_a_receipt` |
| 5 | L:59 | `test_receipts_are_visible_only_to_their_parties` |
| 6 | L:79 | `test_another_users_key_never_replays_my_answer` |
### 10.3 `services/wallet/tests/api/test_concurrency.py`
| # | Location | Name |
|---|---|---|
| 1 | L:29 | `test_parallel_retries_of_one_key_move_money_once` |
| 2 | L:42 | `test_parallel_overdraft_never_goes_negative` |
| 3 | L:51 | `test_crossed_transfers_never_deadlock` |
| 4 | L:67 | `test_parallel_transfers_respect_the_daily_limit` |
| 5 | L:77 | `test_parallel_deposits_with_distinct_keys_all_land` |
### 10.4 `services/wallet/tests/api/test_daily_limit.py`
| # | Location | Name |
|---|---|---|
| 1 | L:22 | `test_transfers_up_to_exactly_the_limit_are_allowed` |
| 2 | L:29 | `test_one_cent_over_the_limit_is_refused` |
| 3 | L:38 | `test_limit_resets_at_sao_paulo_midnight` |
| 4 | L:47 | `test_limit_is_per_sender` |
| 5 | L:53 | `test_refused_transfers_do_not_count` |
| 6 | L:62 | `test_a_limit_refusal_leaves_room_for_a_smaller_transfer` |
### 10.5 `services/wallet/tests/api/test_deposits.py`
| # | Location | Name |
|---|---|---|
| 1 | L:12 | `test_deposit_accepts_the_bounds` |
| 2 | L:21 | `test_deposit_rejects_out_of_bounds` |
| 3 | L:34 | `test_deposit_rejects_non_integer_amounts` |
| 4 | L:46 | `test_deposits_accumulate` |
| 5 | L:53 | `test_deposit_requires_auth` |
| 6 | L:59 | `test_wallet_requires_auth` |
### 10.6 `services/wallet/tests/api/test_errors.py`
| # | Location | Name |
|---|---|---|
| 1 | L:12 | `test_validation_errors_are_problem_details` |
| 2 | L:24 | `test_unknown_route_is_problem_details` |
| 3 | L:31 | `test_wrong_method_is_problem_details` |
| 4 | L:38 | `test_malformed_body_is_problem_details` |
| 5 | L:47 | `test_unexpected_errors_are_problem_details` |
| 6 | L:74 | `test_nul_characters_are_rejected_on_public_routes` |
### 10.7 `services/wallet/tests/api/test_health.py`
| # | Location | Name |
|---|---|---|
| 1 | L:10 | `test_health_pings_the_database` |
| 2 | L:16 | `test_health_reports_an_unreachable_database` |
### 10.8 `services/wallet/tests/api/test_idempotency_deposits.py`
| # | Location | Name |
|---|---|---|
| 1 | L:26 | `test_deposit_replay_returns_the_same_answer_and_moves_money_once` |
| 2 | L:40 | `test_deposit_same_key_other_amount_is_rejected` |
| 3 | L:53 | `test_deposit_same_key_reordered_json_is_a_replay` |
| 4 | L:79 | `test_deposit_requires_a_valid_idempotency_key` |
| 5 | L:91 | `test_two_users_may_use_the_same_key` |
| 6 | L:119 | `test_key_in_progress_answers_409` |
| 7 | L:135 | `test_stale_processing_lease_is_taken_over` |
| 8 | L:151 | `test_key_is_reusable_at_exactly_its_expiry` |
| 9 | L:165 | `test_a_crashed_request_can_be_retried_with_the_same_key` |
| 10 | L:198 | `test_a_request_that_outlives_its_lease_cannot_move_money_twice` |
| 11 | L:242 | `test_deleted_user_with_a_valid_token_gets_401` |
| 12 | L:258 | `test_deposit_replay_is_byte_identical` |
### 10.9 `services/wallet/tests/api/test_idempotency_transfers.py`
| # | Location | Name |
|---|---|---|
| 1 | L:17 | `test_transfer_replay_moves_money_once` |
| 2 | L:31 | `test_transfer_same_key_other_body_is_rejected` |
| 3 | L:41 | `test_same_key_on_the_other_route_is_rejected` |
| 4 | L:50 | `test_refused_transfer_replays_the_refusal` |
| 5 | L:64 | `test_transfer_requires_an_idempotency_key` |
| 6 | L:75 | `test_refusal_is_returned_even_if_storing_it_fails` |
| 7 | L:101 | `test_refusal_replay_is_byte_identical` |
### 10.10 `services/wallet/tests/api/test_keys.py`
| # | Location | Name |
|---|---|---|
| 1 | L:16 | `test_lookup_resolves_email_and_alias_variants` |
| 2 | L:24 | `test_lookup_returns_no_id_or_balance` |
| 3 | L:33 | `test_lookup_unknown_key_is_404` |
| 4 | L:40 | `test_lookup_requires_auth` |
| 5 | L:45 | `test_lookup_rejects_nul_characters` |
| 6 | L:52 | `test_deleted_user_cannot_look_up_keys` |
### 10.11 `services/wallet/tests/api/test_login.py`
| # | Location | Name |
|---|---|---|
| 1 | L:9 | `test_login_accepts_email_variants` |
| 2 | L:21 | `test_login_failures_are_identical` |
| 3 | L:34 | `test_login_matches_accented_email_in_any_unicode_form` |
### 10.12 `services/wallet/tests/api/test_me.py`
| # | Location | Name |
|---|---|---|
| 1 | L:15 | `test_me_returns_the_profile` |
| 2 | L:24 | `test_me_rejects_missing_or_malformed_auth` |
| 3 | L:33 | `test_me_rejects_expired_and_forged_tokens` |
| 4 | L:46 | `test_me_rejects_a_valid_token_for_an_unknown_user` |
| 5 | L:55 | `test_bearer_scheme_is_case_insensitive` |
| 6 | L:62 | `test_alg_none_access_token_is_rejected` |
### 10.13 `services/wallet/tests/api/test_openapi.py`
| # | Location | Name |
|---|---|---|
| 1 | L:52 | `test_openapi_lists_every_v01_route` |
| 2 | L:59 | `test_openapi_documents_idempotency_responses` |
| 3 | L:71 | `test_stored_refusals_declare_the_replay_header` |
| 4 | L:81 | `test_openapi_documents_transfer_refusals` |
| 5 | L:89 | `test_every_error_response_uses_the_problem_schema` |
| 6 | L:99 | `test_every_route_declares_the_default_errors` |
| 7 | L:105 | `test_routes_with_a_body_declare_400` |
| 8 | L:110 | `test_authenticated_routes_declare_bearer_and_401` |
| 9 | L:119 | `test_money_routes_declare_retry_after` |
| 10 | L:123 | `test_signup_declares_the_name_limits` |
| 11 | L:128 | `test_health_declares_its_degraded_answer` |
| 12 | L:135 | `test_responses_are_not_shared_by_reference` |
| 13 | L:149 | `test_answers_link_to_the_receipt` |
| 14 | L:158 | `test_a_deposit_links_to_the_statement` |
| 15 | L:174 | `test_throttled_routes_declare_429` |
| 16 | L:180 | `test_transfers_declare_the_antifraud_answers` |
### 10.14 `services/wallet/tests/api/test_rate_limits.py`
| # | Location | Name |
|---|---|---|
| 1 | L:50 | `test_sixth_attempt_is_throttled_even_with_the_right_password` |
| 2 | L:59 | `test_window_reopens_after_15_minutes` |
| 3 | L:68 | `test_success_clears_the_bucket` |
| 4 | L:76 | `test_successful_logins_are_never_throttled` |
| 5 | L:82 | `test_email_variants_share_one_bucket` |
| 6 | L:90 | `test_unknown_email_is_throttled_the_same_way` |
| 7 | L:100 | `test_parallel_guesses_never_exceed_the_limit` |
| 8 | L:111 | `test_31st_signup_from_one_address_is_throttled` |
| 9 | L:124 | `test_signups_from_another_address_are_not_throttled` |
| 10 | L:136 | `test_parallel_signups_never_exceed_the_limit` |
| 11 | L:141 | `test_31st_lookup_is_throttled` |
| 12 | L:149 | `test_transfers_and_lookups_share_the_bucket` |
| 13 | L:159 | `test_throttled_transfer_is_not_stored` |
| 14 | L:179 | `test_replays_cost_a_lookup` |
| 15 | L:190 | `test_one_users_lookups_do_not_throttle_another` |
### 10.15 `services/wallet/tests/api/test_receipt.py`
| # | Location | Name |
|---|---|---|
| 1 | L:19 | `test_sender_reads_the_receipt` |
| 2 | L:38 | `test_transfer_without_description_has_null` |
| 3 | L:48 | `test_malformed_id_is_422` |
### 10.16 `services/wallet/tests/api/test_refresh.py`
| # | Location | Name |
|---|---|---|
| 1 | L:18 | `test_refresh_rotates_the_pair` |
| 2 | L:29 | `test_reusing_a_rotated_refresh_token_revokes_the_family` |
| 3 | L:41 | `test_reuse_does_not_touch_other_sessions` |
| 4 | L:51 | `test_logout_revokes_the_refresh_token` |
| 5 | L:62 | `test_unknown_refresh_token_is_401` |
| 6 | L:68 | `test_logout_with_a_rotated_token_revokes_the_family` |
| 7 | L:80 | `test_expired_refresh_token_is_rejected` |
### 10.17 `services/wallet/tests/api/test_signup.py`
| # | Location | Name |
|---|---|---|
| 1 | L:11 | `test_signup_creates_user_with_email_key_and_optional_alias` |
| 2 | L:32 | `test_signup_without_alias_has_only_the_email_key` |
| 3 | L:50 | `test_signup_rejects_out_of_bounds_fields` |
| 4 | L:70 | `test_signup_accepts_the_bounds` |
| 5 | L:77 | `test_duplicate_email_is_409_case_insensitive` |
| 6 | L:89 | `test_name_limit_counts_the_spaces_that_were_sent` |
| 7 | L:96 | `test_duplicate_alias_is_409_case_insensitive` |
| 8 | L:106 | `test_signup_starts_with_zero_balance` |
### 10.18 `services/wallet/tests/api/test_statement.py`
| # | Location | Name |
|---|---|---|
| 1 | L:30 | `test_statement_lists_newest_first_with_counterparty` |
| 2 | L:48 | `test_statement_defaults_to_20_items` |
| 3 | L:57 | `test_statement_pages_cover_everything_once` |
| 4 | L:67 | `test_statement_last_page_has_no_cursor_when_exact` |
| 5 | L:76 | `test_statement_is_stable_under_inserts` |
| 6 | L:88 | `test_empty_statement` |
| 7 | L:94 | `test_statement_rejects_limit_out_of_range` |
| 8 | L:102 | `test_statement_accepts_limit_bounds` |
| 9 | L:124 | `test_statement_rejects_garbage_cursor` |
| 10 | L:131 | `test_statement_never_shows_other_users_entries` |
| 11 | L:137 | `test_statement_requires_auth` |
| 12 | L:142 | `test_statement_rejects_overlong_cursor_as_invalid_cursor` |
| 13 | L:151 | `test_entries_carry_the_transfer_id` |
### 10.19 `services/wallet/tests/api/test_transfers.py`
| # | Location | Name |
|---|---|---|
| 1 | L:13 | `test_transfer_moves_money_between_wallets` |
| 2 | L:28 | `test_transfer_by_alias_variant` |
| 3 | L:36 | `test_transfer_of_the_exact_balance_leaves_zero` |
| 4 | L:44 | `test_transfer_one_cent_above_balance_is_refused` |
| 5 | L:61 | `test_transfer_to_own_key_is_refused` |
| 6 | L:71 | `test_transfer_to_unknown_key_is_404` |
| 7 | L:83 | `test_transfer_rejects_invalid_amounts` |
| 8 | L:92 | `test_transfer_of_bigint_max_is_insufficient_funds_not_a_crash` |
| 9 | L:102 | `test_transfer_description_max_140` |
| 10 | L:109 | `test_transfer_requires_auth` |
| 11 | L:119 | `test_transfer_rejects_nul_characters` |
| 12 | L:130 | `test_transfer_accepts_an_explicit_null_description` |
### 10.20 `services/wallet/tests/contract/test_antifraud_pact.py`
| # | Location | Name |
|---|---|---|
| 1 | L:36 | `test_wallet_contract_with_antifraud` |
### 10.21 `services/wallet/tests/fuzz/test_schema.py`
| # | Location | Name |
|---|---|---|
| 1 | L:18 | `test_api_matches_its_contract` |
### 10.22 `services/wallet/tests/fuzz/test_stateful.py`
| # | Location | Name |
|---|---|---|
| 1 | L:16 | `test_workflows_follow_the_links` |
### 10.23 `services/wallet/tests/integration/test_antifraud_client.py`
| # | Location | Name |
|---|---|---|
| 1 | L:110 | `test_reads_a_decision` |
| 2 | L:115 | `test_sends_only_the_facts` |
| 3 | L:128 | `test_any_status_but_200_is_unavailable` |
| 4 | L:135 | `test_redirect_is_not_followed` |
| 5 | L:158 | `test_answer_outside_the_contract_is_unavailable` |
| 6 | L:165 | `test_connection_refused_is_unavailable` |
| 7 | L:187 | `test_slow_answer_is_unavailable` |
| 8 | L:196 | `test_ignores_proxy_settings` |
| 9 | L:204 | `test_trailing_slash_in_the_url` |
| 10 | L:210 | `test_unavailable_is_a_retryable_answer_that_is_never_stored` |
| 11 | L:217 | `test_an_idle_connection_is_dropped_before_the_server_closes_it` |
### 10.24 `services/wallet/tests/integration/test_idempotency_service.py`
| # | Location | Name |
|---|---|---|
| 1 | L:25 | `test_release_lets_the_same_key_run_again` |
| 2 | L:41 | `test_fingerprint_ignores_key_order` |
| 3 | L:47 | `test_fingerprint_depends_on_the_route` |
| 4 | L:54 | `test_locked_wallet_shows_the_balance_committed_before_the_lock` |
| 5 | L:71 | `test_a_superseded_lease_cannot_complete_or_release` |
| 6 | L:92 | `test_only_a_missing_user_becomes_unauthorized` |
### 10.25 `services/wallet/tests/integration/test_ledger_invariant.py`
| # | Location | Name |
|---|---|---|
| 1 | L:16 | `test_balance_equals_ledger_sum_after_deposits` |
| 2 | L:28 | `test_balance_equals_ledger_sum_after_mixed_sequence` |
### 10.26 `services/wallet/tests/integration/test_migrations.py`
| # | Location | Name |
|---|---|---|
| 1 | L:20 | `test_migrations_backfill_and_downgrade` |
### 10.27 `services/wallet/tests/integration/test_rate_limit_service.py`
| # | Location | Name |
|---|---|---|
| 1 | L:33 | `test_parallel_hits_are_all_counted` |
| 2 | L:39 | `test_parallel_hits_never_exceed_the_limit` |
| 3 | L:45 | `test_refused_hits_do_not_extend_the_window` |
| 4 | L:53 | `test_clear_commits_with_the_caller` |
### 10.28 `services/wallet/tests/integration/test_schema.py`
| # | Location | Name |
|---|---|---|
| 1 | L:13 | `test_wallet_balance_cannot_go_negative` |
| 2 | L:24 | `test_new_wallet_starts_at_zero` |
| 3 | L:40 | `test_app_role_cannot_rewrite_the_ledger` |
| 4 | L:46 | `test_app_role_can_insert_ledger_entries` |
| 5 | L:59 | `test_migrations_are_at_head` |
| 6 | L:65 | `test_idempotency_keys_are_unique_per_user` |
| 7 | L:80 | `test_app_role_can_delete_idempotency_keys` |
| 8 | L:85 | `test_transfers_require_a_business_date` |
### 10.29 `services/wallet/tests/property/test_money_machine.py`
| # | Location | Name |
|---|---|---|
| 1 | L:213 | `test_money_machine` |
### 10.30 `services/wallet/tests/unit/test_clock.py`
| # | Location | Name |
|---|---|---|
| 1 | L:17 | `test_business_date_uses_sao_paulo` |
| 2 | L:21 | `test_system_clock_is_aware_utc` |
### 10.31 `services/wallet/tests/unit/test_config.py`
| # | Location | Name |
|---|---|---|
| 1 | L:20 | `test_settings_read_env_and_keep_token_defaults` |
| 2 | L:33 | `test_settings_reject_a_short_jwt_secret` |
| 3 | L:38 | `test_create_app_exposes_openapi_and_title` |
| 4 | L:44 | `test_antifraud_url_is_required` |
| 5 | L:52 | `test_antifraud_deadline_must_fit_inside_the_lease` |
| 6 | L:58 | `test_antifraud_deadline_just_below_the_lease_is_accepted` |
| 7 | L:63 | `test_antifraud_url_must_be_an_http_url` |
### 10.32 `services/wallet/tests/unit/test_cursor.py`
| # | Location | Name |
|---|---|---|
| 1 | L:16 | `test_cursor_round_trip_keeps_microseconds_and_tz` |
| 2 | L:36 | `test_decode_cursor_rejects_garbage` |
### 10.33 `services/wallet/tests/unit/test_isolation.py`
| # | Location | Name |
|---|---|---|
| 1 | L:13 | `test_never_imports_the_other_service` |
### 10.34 `services/wallet/tests/unit/test_keys.py`
| # | Location | Name |
|---|---|---|
| 1 | L:15 | `test_normalize_email_trims_and_lowercases` |
| 2 | L:33 | `test_alias_boundaries_and_charset` |
| 3 | L:37 | `test_normalize_alias_trims_and_lowercases` |
| 4 | L:45 | `test_mask_email_keeps_first_char_and_domain` |
| 5 | L:49 | `test_classify_key_routes_by_at_sign` |
| 6 | L:54 | `test_normalize_email_applies_nfc` |
### 10.35 `services/wallet/tests/unit/test_money.py`
| # | Location | Name |
|---|---|---|
| 1 | L:8 | `test_money_constants_match_the_spec` |
### 10.36 `services/wallet/tests/unit/test_rate_limit.py`
| # | Location | Name |
|---|---|---|
| 1 | L:23 | `test_seconds_left_rounds_up_and_is_never_zero` |
| 2 | L:28 | `test_login_bucket_uses_the_normalized_email` |
| 3 | L:43 | `test_signup_bucket_is_one_per_network_a_person_holds` |
| 4 | L:47 | `test_default_policies` |
| 5 | L:53 | `test_each_refusal_carries_its_own_retry_after` |
### 10.37 `services/wallet/tests/unit/test_retryable.py`
| # | Location | Name |
|---|---|---|
| 1 | L:14 | `test_is_retryable_db_error` |
| 2 | L:20 | `test_other_errors_are_not_retryable` |
### 10.38 `services/wallet/tests/unit/test_security.py`
| # | Location | Name |
|---|---|---|
| 1 | L:22 | `test_password_hash_is_argon2id_and_verifies` |
| 2 | L:29 | `test_access_token_round_trip` |
| 3 | L:34 | `test_access_token_lives_900_seconds` |
| 4 | L:41 | `test_access_token_expires_after_900_seconds` |
| 5 | L:48 | `test_forged_access_tokens_are_rejected` |
| 6 | L:62 | `test_refresh_tokens_are_random_and_only_the_hash_is_derivable` |
### 10.39 `services/antifraud/tests/test_api.py`
| # | Location | Name |
|---|---|---|
| 1 | L:15 | `test_approves` |
| 2 | L:21 | `test_denies_with_the_reason` |
| 3 | L:27 | `test_the_largest_wallet_amount_gets_a_decision` |
| 4 | L:48 | `test_invalid_requests_are_422` |
| 5 | L:58 | `test_openapi_declares_the_422_that_is_sent` |
| 6 | L:71 | `test_health` |
### 10.40 `services/antifraud/tests/test_isolation.py`
| # | Location | Name |
|---|---|---|
| 1 | L:13 | `test_never_imports_the_other_service` |
### 10.41 `services/antifraud/tests/test_pact_provider.py`
| # | Location | Name |
|---|---|---|
| 1 | L:40 | `test_antifraud_honors_the_wallet_contract` |
### 10.42 `services/antifraud/tests/test_rules.py`
| # | Location | Name |
|---|---|---|
| 1 | L:21 | `test_rules_at_their_boundaries` |
### 10.43 `services/wallet/tests/unit/test_web_dates.py`
| # | Location | Name |
|---|---|---|
| 1 | L:22 | `test_when_uses_the_sao_paulo_day` |
| 2 | L:33 | `test_when_shows_the_year_only_for_other_years` |
| 3 | L:37 | `test_instant_text` |
### 10.44 `services/wallet/tests/unit/test_web_money.py`
| # | Location | Name |
|---|---|---|
| 1 | L:25 | `test_parse_accepts_brazilian_amounts` |
| 2 | L:51 | `test_parse_refuses_ambiguous_or_foreign_text` |
| 3 | L:57 | `test_format_then_parse_returns_the_same_cents` |
| 4 | L:70 | `test_format_signs` |
### 10.45 `services/wallet/tests/web/test_deposit.py`
| # | Location | Name |
|---|---|---|
| 1 | L:35 | `test_deposit_updates_the_home_fragments` |
| 2 | L:49 | `test_same_key_deposits_once` |
| 3 | L:72 | `test_deposit_boundaries` |
| 4 | L:85 | `test_deposit_format_error` |
| 5 | L:96 | `test_malformed_key_is_refused` |
| 6 | L:103 | `test_key_used_for_another_amount_moves_nothing` |
| 7 | L:119 | `test_session_lost_before_the_deposit` |
| 8 | L:129 | `test_unexpected_failure_keeps_the_key` |
| 9 | L:150 | `test_settle_reads_raised_and_replayed_refusals_alike` |
| 10 | L:181 | `test_settle_reads_retry_after_and_hides_crashes` |
| 11 | L:194 | `test_deposit_is_reported_even_if_the_page_cannot_refresh` |
| 12 | L:215 | `test_only_deliberate_answers_are_marked` |
### 10.46 `services/wallet/tests/web/test_home.py`
| # | Location | Name |
|---|---|---|
| 1 | L:18 | `test_home_shows_the_ledger` |
| 2 | L:38 | `test_home_escapes_untrusted_text` |
| 3 | L:49 | `test_home_shows_only_own_data` |
| 4 | L:60 | `test_no_name_can_break_the_home_page` |
### 10.47 `services/wallet/tests/web/test_load_older.py`
| # | Location | Name |
|---|---|---|
| 1 | L:17 | `test_load_older_is_stable_under_inserts` |
| 2 | L:41 | `test_short_statement_has_no_button` |
| 3 | L:50 | `test_bad_cursor_is_an_error_not_a_crash` |
### 10.48 `services/wallet/tests/web/test_login.py`
| # | Location | Name |
|---|---|---|
| 1 | L:23 | `test_login_page_is_served` |
| 2 | L:31 | `test_login_opens_a_session` |
| 3 | L:51 | `test_cookie_is_not_secure_when_configured_off` |
| 4 | L:59 | `test_login_refusals_are_shown` |
| 5 | L:72 | `test_unusable_email_is_an_ordinary_refusal` |
| 6 | L:78 | `test_sixth_failure_says_when_to_retry` |
| 7 | L:88 | `test_open_session_skips_the_login_page` |
| 8 | L:94 | `test_logout_revokes_in_the_database` |
### 10.49 `services/wallet/tests/web/test_receipt.py`
| # | Location | Name |
|---|---|---|
| 1 | L:17 | `test_receipt_for_both_parties` |
| 2 | L:48 | `test_receipt_hidden_from_others` |
### 10.50 `services/wallet/tests/web/test_security.py`
| # | Location | Name |
|---|---|---|
| 1 | L:42 | `test_there_are_posts_to_guard` |
| 2 | L:51 | `test_post_needs_the_same_origin` |
| 3 | L:64 | `test_security_headers` |
| 4 | L:72 | `test_pages_carry_no_inline_code` |
| 5 | L:80 | `test_unexpected_error_page_hides_internals` |
| 6 | L:97 | `test_malformed_form_is_a_400_page` |
| 7 | L:110 | `test_unknown_paths_and_the_api_keep_problem_json` |
| 8 | L:116 | `test_openapi_has_no_html_route` |
| 9 | L:124 | `test_static_files_are_served` |
| 10 | L:128 | `test_layers_do_not_import_web` |
### 10.51 `services/wallet/tests/web/test_session.py`
| # | Location | Name |
|---|---|---|
| 1 | L:16 | `test_signed_in_user_opens_the_home` |
| 2 | L:21 | `test_page_without_session_goes_to_login` |
| 3 | L:31 | `test_htmx_request_without_session_redirects_the_browser` |
| 4 | L:46 | `test_dead_sessions_are_refused` |
| 5 | L:56 | `test_api_ignores_the_session_cookie` |
### 10.52 `services/wallet/tests/web/test_signup.py`
| # | Location | Name |
|---|---|---|
| 1 | L:17 | `test_signup_page_is_served` |
| 2 | L:23 | `test_signup_lands_on_home_signed_in` |
| 3 | L:42 | `test_signup_errors_sit_on_their_field` |
| 4 | L:58 | `test_signup_without_login_goes_to_login` |
| 5 | L:68 | `test_open_session_skips_the_signup_page` |
| 6 | L:74 | `test_throttled_signup_says_when_to_try_again` |
### 10.53 `services/wallet/tests/web/test_transfer.py`
| # | Location | Name |
|---|---|---|
| 1 | L:64 | `test_form_shows_what_is_available` |
| 2 | L:70 | `test_review_shows_who_receives` |
| 3 | L:94 | `test_review_field_errors` |
| 4 | L:112 | `test_review_counts_as_a_key_lookup` |
| 5 | L:123 | `test_send_pays_and_opens_the_receipt` |
| 6 | L:134 | `test_blank_description_is_none` |
| 7 | L:142 | `test_same_key_pays_once` |
| 8 | L:167 | `test_refusals_return_to_the_form` |
| 9 | L:186 | `test_daily_limit_returns_to_the_form` |
| 10 | L:196 | `test_denied_transfer_names_no_rule` |
| 11 | L:213 | `test_outage_keeps_the_key_and_retry_pays_once` |
| 12 | L:237 | `test_in_progress_keeps_the_key` |
| 13 | L:265 | `test_unexpected_failure_never_says_not_sent` |
| 14 | L:283 | `test_rate_limited_transfer_keeps_the_key` |
| 15 | L:298 | `test_malformed_key_moves_nothing` |
| 16 | L:311 | `test_session_lost_before_sending` |
| 17 | L:325 | `test_throttled_check_never_denies_a_payment` |
| 18 | L:342 | `test_doubt_is_remembered_until_a_definite_answer` |
| 19 | L:356 | `test_only_deliberate_answers_are_marked` |
### 10.54 `services/wallet/tests/ui/test_accessibility.py`
| # | Location | Name |
|---|---|---|
| 1 | L:24 | `test_page_has_no_violations` |
### 10.55 `services/wallet/tests/ui/test_compare.py`
| # | Location | Name |
|---|---|---|
| 1 | L:53 | `test_up_to_a_thousandth_of_the_pixels_may_differ` |
| 2 | L:57 | `test_more_than_that_fails_with_the_evidence` |
| 3 | L:63 | `test_another_size_fails` |
| 4 | L:69 | `test_a_missing_baseline_fails_and_is_not_written` |
| 5 | L:77 | `test_updating_writes_the_picture` |
### 10.56 `services/wallet/tests/ui/test_dialog.py`
| # | Location | Name |
|---|---|---|
| 1 | L:15 | `test_dialog_by_keyboard` |
### 10.57 `services/wallet/tests/ui/test_journeys.py`
| # | Location | Name |
|---|---|---|
| 1 | L:14 | `test_new_user_reaches_a_receipt` |
| 2 | L:46 | `test_load_older` |
| 3 | L:59 | `test_load_older_moves_the_focus_to_the_first_new_row` |
| 4 | L:70 | `test_deposit_moves_the_focus_to_its_result` |
| 5 | L:78 | `test_quick_value_fills_the_deposit` |
### 10.58 `services/wallet/tests/ui/test_phone.py`
| # | Location | Name |
|---|---|---|
| 1 | L:14 | `test_phone_journey` |
| 2 | L:26 | `test_long_text_does_not_widen_the_page` |
| 3 | L:49 | `test_no_console_errors` |
| 4 | L:68 | `test_header_keeps_log_out_beside_the_logo` |
### 10.59 `services/wallet/tests/ui/test_resilience.py`
| # | Location | Name |
|---|---|---|
| 1 | L:44 | `test_double_click_pays_once` |
| 2 | L:50 | `test_going_back_and_sending_again_pays_once` |
| 3 | L:62 | `test_outage_then_try_again_pays_once` |
| 4 | L:77 | `test_lost_answer_is_never_reported_as_not_sent` |
| 5 | L:95 | `test_leaving_a_doubt_shows_the_activity` |
| 6 | L:112 | `test_an_answer_that_is_not_ours_keeps_the_doubt` |
| 7 | L:131 | `test_a_failure_before_the_transfer_code_keeps_the_doubt` |
| 8 | L:159 | `test_escape_cannot_leave_a_payment_in_flight` |
| 9 | L:186 | `test_load_older_says_when_it_fails` |
| 10 | L:224 | `test_back_after_logout_shows_nothing` |
| 11 | L:234 | `test_refusal_is_visible_and_focused` |
### 10.60 `services/wallet/tests/ui/test_visual.py`
| # | Location | Name |
|---|---|---|
| 1 | L:33 | `test_screen_matches_its_baseline` |
### 10.61 `services/wallet/tests/api/test_login_load.py`
| # | Location | Name |
|---|---|---|
| 1 | L:40 | `test_a_login_does_not_block_other_requests` |
| 2 | L:56 | `test_waiting_logins_hold_no_connection` |
### 10.62 `performance/tests/test_gate.py`
| # | Location | Name |
|---|---|---|
| 1 | L:16 | `test_at_the_limits_it_passes` |
| 2 | L:30 | `test_each_problem_is_a_reason` |
| 3 | L:34 | `test_a_route_without_a_limit_is_a_reason` |
| 4 | L:39 | `test_nothing_measured_fails_every_route` |
| 5 | L:44 | `test_every_problem_of_a_route_is_reported` |
| 6 | L:48 | `test_table_shows_each_route_next_to_its_limit` |
### 10.63 `performance/tests/test_money.py`
| # | Location | Name |
|---|---|---|
| 1 | L:21 | `test_money_that_adds_up_has_no_problem` |
| 2 | L:25 | `test_a_balance_that_differs_from_its_ledger_is_named` |
| 3 | L:33 | `test_total_must_equal_the_deposits` |
| 4 | L:40 | `test_a_negative_balance_is_named` |
| 5 | L:45 | `test_a_transfer_that_did_not_move_its_amount_is_counted` |
| 6 | L:63 | `test_confirmed_money_that_is_not_stored` |
| 7 | L:67 | `test_more_stored_than_confirmed_points_at_a_used_database` |
| 8 | L:74 | `test_an_empty_database_is_a_problem` |
