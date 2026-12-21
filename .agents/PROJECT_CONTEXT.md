# PROJECT_CONTEXT.md — Master Architecture and Domain Context · pytest-wallet-api-suite

> **Updated:** 2026-12-21 · Working rules: `AGENTS.md` · Status and backlog: `ROADMAP.md` · History: `LOGS.md`.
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
Wallet & transfers API (FastAPI + PostgreSQL 17) and its test-first pytest suite, in one repo. Purpose: a public portfolio repo covering pytest, Docker, Testcontainers, Pact, Newman, Playwright a11y/visual and a written test strategy, basic → advanced across releases. **Status:** v0.2.1 delivered (design `docs/superpowers/specs/2026-12-21-wallet-api-design.md`).

| Test file / group | Qty | Scope | Notes |
|---|---|---|---|
| `tests/unit` | 22 | pure rules, codec, JWT, Argon2id | no DB |
| `tests/integration` | 16 | constraints, grants, migrations, ledger invariant | Testcontainers |
| `tests/api` | 98 | every route over HTTP | Testcontainers |
| `tests/property` | 1 | Hypothesis state machine over the real API | Testcontainers |
| **Total** | **137** | 217 executions (parametrized) | branch coverage 97.88% |

Current state of exceptions (disabled, pending validation): see `ROADMAP.md` §1. History: `LOGS.md` §1.

---

## 2. Technology Stack
- Decided 2026-12-21 (operator): Python 3.13 + **uv** · **FastAPI** + **SQLAlchemy 2 async** + **Alembic** + **PostgreSQL 17** · UI **Jinja2 + HTMX** · antifraud microservice (FastAPI).
- Tests: **pytest** + httpx + **Testcontainers** · **Hypothesis** + **Schemathesis** · **Pact** (pact-python) + **Postman/Newman** · **Playwright for Python** + axe-core + visual snapshots · **Locust**.
- Gates: ruff (lint + format) + mypy strict + pytest-cov ≥ 90% + pre-commit · CI: GitHub Actions · report: **Allure** on GitHub Pages.

---

## 3. Directory Structure
```text
src/wallet/        # api/ (routers, errors, deps) → services/ → repositories/ ; core/ (config, money, keys, cursor, security) ; db/ (models, session) ; schemas/
migrations/        # Alembic (0001 initial schema + grants)
scripts/db/        # create_app_role.sql (+ compose init wrapper)
tests/             # unit/ · integration/ · api/ · conftest.py (Testcontainers) · factories.py
docs/              # test-strategy.md · superpowers/ (specs, plans)
.github/workflows/ # ci.yml (quality, test, docker, Allure report)
```

---

## 4. Environment Variables and Configuration
- `DATABASE_URL` (app, role `wallet_app`), `MIGRATIONS_DATABASE_URL` (owner), `JWT_SECRET` (≥ 32 chars), optional `ACCESS_TOKEN_TTL_SECONDS` (900), `REFRESH_TOKEN_TTL_SECONDS` (604800), `DAILY_TRANSFER_LIMIT_CENTS` (500000), `IDEMPOTENCY_LEASE_SECONDS` (30), `IDEMPOTENCY_TTL_HOURS` (24); tests: `HYPOTHESIS_PROFILE` (`dev`/`ci`) — git-ignored `.env`, template `.env.example`. Compose: `OWNER_DB_PASSWORD`, `APP_DB_PASSWORD` with dev-only defaults.

---

## 5. Architecture
- FastAPI `create_app(settings)` (engine created in the factory: `httpx.ASGITransport` skips lifespan) → services (one transaction per request) → repositories (SQLAlchemy 2 async, asyncpg) → PostgreSQL 17. Tests: Testcontainers Postgres per session, truncate after each DB test. UI (v0.5) and antifraud service (v0.4) not built yet.

---

<!-- end-hot -->

# On-demand sections (cold) — open through the Map; §10.0 is the only hot block below this point

## 6. Business and Domain Rules
### Wallets and transfers
- Money in integer cents; deposit 100–1 000 000 inclusive; transfer amount 1–2^63−1 (`StrictInt`), description ≤ 140.
- Transfer checks in order: key exists (404 `key_not_found`) → not self (422 `self_transfer`) → lock both wallets `FOR UPDATE` in id order → balance (422 `insufficient_funds`) → São Paulo day total + amount ≤ 500 000 (422 `daily_limit_exceeded`) → write; the CHECK stays as last guard. A refusal writes no money rows.
- Every movement is a ledger entry; `wallets.balance_cents == SUM(ledger_entries.amount_cents)` (tested).
- Keys: email key automatic; alias `^[a-z0-9._]{3,30}$`; both normalized (trim + lowercase); lookup returns name + masked email only.
- Signup: name 1–80 (trimmed), password 8–128, email unique case-insensitive and NFC-normalized (login matches composed or decomposed accents).
- Text inputs reject NUL (U+0000) with 422 — PostgreSQL text cannot store it.

## 7. Permissions and Access
- Every `/v1` route except signup/login/refresh/logout needs `Authorization: Bearer <access>`; missing/malformed/forged/expired/unknown-user → 401 `unauthorized`.
- DB: `wallet_app` has `SELECT, INSERT` on `ledger_entries`, `SELECT, INSERT, UPDATE` on the other tables; migrations and cleanup run as the owner.

## 8. Contracts per Route / Interface `[ROUTE]`
| `[ROUTE]` | Contract | Source (PR/issue) |
|---|---|---|
| `POST /v1/auth/signup` | 201 `{id,name,email,keys[]}` · 409 `email_taken`/`alias_taken` · 422 | P1-01 |
| `POST /v1/auth/login` | 200 `{access_token,refresh_token,token_type,expires_in:900}` · 401 `invalid_credentials` (same body for unknown email) | P1-01 |
| `POST /v1/auth/refresh` | 200 new pair, old revoked · 401 `invalid_refresh_token` · 401 `token_reused` (family revoked) | P1-01 |
| `POST /v1/auth/logout` | 204 · 401 `invalid_refresh_token` · 401 `token_reused` for an already-rotated token (family revoked) | P1-01, P1-02 |
| `GET /v1/me` | 200 profile + keys (email first) | P1-01 |
| `GET /v1/wallet` | 200 `{balance_cents}` | P1-01 |
| `POST /v1/wallet/deposits` | header `Idempotency-Key` required · 201 `{entry_id,balance_cents}` · 422 · replay 201 + `Idempotent-Replayed: true` · 409 `idempotency_in_progress` · 422 `idempotency_key_reused` | P1-01, P1-02 |
| `GET /v1/keys/{key}` | 200 `{name,masked_email}` · 404 `key_not_found` | P1-01 |
| `POST /v1/transfers` | header `Idempotency-Key` required · 201 `{id,amount_cents,to{name,masked_email},balance_cents,status:"completed",created_at}` · 404/422 (`daily_limit_exceeded` included) · replays and 409 as deposits · 409 `concurrent_update` | P1-01, P1-02 |
| `GET /v1/wallet/statement` | 200 `{items[{id,type,amount_cents,created_at,description,counterparty}],next_cursor}`; `limit` 1–100 (20); 422 `invalid_cursor` | P1-01 |
| `GET /health` | 200 `{status:ok,database:ok}` · 503 `{status:degraded,database:unreachable}` | P1-01 |
| every error | RFC 9457 `application/problem+json` `{type,title,status,detail,code[,errors]}`; unexpected → 500 `internal_error`, logged, no internals | P1-01 |

## 9. Money and idempotency
- `Idempotency-Key` `^[A-Za-z0-9_-]{8,64}$`, unique per user; fingerprint = SHA-256 of method + path + canonical validated body. Reserve in its own transaction (lease 30 s, TTL 24 h); the answer (success or AppError refusal) is stored with the money as JSON text (byte-identical replays, migration 0003); if storing a refusal fails, the refusal is still answered and logged; unexpected errors release the key; a token whose user was deleted → 401 at reservation. OpenAPI declares the 409/422 codes and the `Idempotent-Replayed` header. Stale lease or expired key (`expires_at <= now`) → taken over with a new `lease_id` (fencing token); `complete`/`release` require the current lease, so a request that outlived its lease rolls its money back and answers 409.
- Transfers lock both wallets in id order (`populate_existing`, so checks read the locked row); daily limit 500 000 cents per sender per `America/Sao_Paulo` day, stored as `transfers.business_date` from the injected clock (`app.state.clock`).
- Proofs: `tests/api/test_concurrency.py` (parallel requests) and `tests/property/test_money_machine.py` (Hypothesis).

## 10. Canonical Inventory of tests
> **How to use:** Grep by route, PR, name or tag — the §10.0 index says where it is; each §10.x row has the location (`L:` checked by Grep), the name and what it does/validates. Sync: `AGENTS.md` `[R-SYNC]`.

### 10.0 Index `[HOT]`
| File · group | Identifiers | Qty | Area | Routes · PR |
|---|---|---|---|---|
| `tests/api/test_concurrency.py` | api | 5 | concurrency | v0.2 |
| `tests/api/test_daily_limit.py` | api | 6 | daily_limit | v0.2 |
| `tests/api/test_deposits.py` | api | 6 | deposits | v0.1 |
| `tests/api/test_errors.py` | api | 5 | errors | v0.1 |
| `tests/api/test_health.py` | api | 2 | health | v0.1 |
| `tests/api/test_idempotency_deposits.py` | api | 12 | idempotency_deposits | v0.2 |
| `tests/api/test_idempotency_transfers.py` | api | 7 | idempotency_transfers | v0.2 |
| `tests/api/test_keys.py` | api | 5 | keys | v0.1 |
| `tests/api/test_login.py` | api | 3 | login | v0.1 |
| `tests/api/test_me.py` | api | 6 | me | v0.1 |
| `tests/api/test_openapi.py` | api | 3 | openapi | v0.1 |
| `tests/api/test_refresh.py` | api | 7 | refresh | v0.1 |
| `tests/api/test_signup.py` | api | 7 | signup | v0.1 |
| `tests/api/test_statement.py` | api | 12 | statement | v0.1 |
| `tests/api/test_transfers.py` | api | 12 | transfers | v0.1 |
| `tests/integration/test_idempotency_service.py` | integration | 5 | idempotency_service | v0.2 |
| `tests/integration/test_ledger_invariant.py` | integration | 2 | ledger_invariant | v0.1 |
| `tests/integration/test_migrations.py` | integration | 1 | migrations | v0.2.1 |
| `tests/integration/test_schema.py` | integration | 8 | schema | v0.1 |
| `tests/property/test_money_machine.py` | property | 1 | money_machine | v0.2 |
| `tests/unit/test_clock.py` | unit | 2 | clock | v0.2 |
| `tests/unit/test_config.py` | unit | 3 | config | v0.1 |
| `tests/unit/test_cursor.py` | unit | 2 | cursor | v0.1 |
| `tests/unit/test_keys.py` | unit | 6 | keys | v0.1 |
| `tests/unit/test_money.py` | unit | 1 | money | v0.1 |
| `tests/unit/test_retryable.py` | unit | 2 | retryable | v0.2 |
| `tests/unit/test_security.py` | unit | 6 | security | v0.1 |

### 10.1 `tests/api/test_concurrency.py`
| # | Location | Name |
|---|---|---|
| 1 | L:29 | `test_parallel_retries_of_one_key_move_money_once` |
| 2 | L:42 | `test_parallel_overdraft_never_goes_negative` |
| 3 | L:51 | `test_crossed_transfers_never_deadlock` |
| 4 | L:67 | `test_parallel_transfers_respect_the_daily_limit` |
| 5 | L:77 | `test_parallel_deposits_with_distinct_keys_all_land` |
### 10.2 `tests/api/test_daily_limit.py`
| # | Location | Name |
|---|---|---|
| 1 | L:22 | `test_transfers_up_to_exactly_the_limit_are_allowed` |
| 2 | L:29 | `test_one_cent_over_the_limit_is_refused` |
| 3 | L:38 | `test_limit_resets_at_sao_paulo_midnight` |
| 4 | L:47 | `test_limit_is_per_sender` |
| 5 | L:53 | `test_refused_transfers_do_not_count` |
| 6 | L:62 | `test_a_limit_refusal_leaves_room_for_a_smaller_transfer` |
### 10.3 `tests/api/test_deposits.py`
| # | Location | Name |
|---|---|---|
| 1 | L:12 | `test_deposit_accepts_the_bounds` |
| 2 | L:21 | `test_deposit_rejects_out_of_bounds` |
| 3 | L:34 | `test_deposit_rejects_non_integer_amounts` |
| 4 | L:46 | `test_deposits_accumulate` |
| 5 | L:53 | `test_deposit_requires_auth` |
| 6 | L:59 | `test_wallet_requires_auth` |
### 10.4 `tests/api/test_errors.py`
| # | Location | Name |
|---|---|---|
| 1 | L:12 | `test_validation_errors_are_problem_details` |
| 2 | L:24 | `test_unknown_route_is_problem_details` |
| 3 | L:31 | `test_wrong_method_is_problem_details` |
| 4 | L:37 | `test_unexpected_errors_are_problem_details` |
| 5 | L:64 | `test_nul_characters_are_rejected_on_public_routes` |
### 10.5 `tests/api/test_health.py`
| # | Location | Name |
|---|---|---|
| 1 | L:10 | `test_health_pings_the_database` |
| 2 | L:16 | `test_health_reports_an_unreachable_database` |
### 10.6 `tests/api/test_idempotency_deposits.py`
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
### 10.7 `tests/api/test_idempotency_transfers.py`
| # | Location | Name |
|---|---|---|
| 1 | L:17 | `test_transfer_replay_moves_money_once` |
| 2 | L:30 | `test_transfer_same_key_other_body_is_rejected` |
| 3 | L:40 | `test_same_key_on_the_other_route_is_rejected` |
| 4 | L:49 | `test_refused_transfer_replays_the_refusal` |
| 5 | L:63 | `test_transfer_requires_an_idempotency_key` |
| 6 | L:74 | `test_refusal_is_returned_even_if_storing_it_fails` |
| 7 | L:100 | `test_refusal_replay_is_byte_identical` |
### 10.8 `tests/api/test_keys.py`
| # | Location | Name |
|---|---|---|
| 1 | L:14 | `test_lookup_resolves_email_and_alias_variants` |
| 2 | L:22 | `test_lookup_returns_no_id_or_balance` |
| 3 | L:31 | `test_lookup_unknown_key_is_404` |
| 4 | L:38 | `test_lookup_requires_auth` |
| 5 | L:43 | `test_lookup_rejects_nul_characters` |
### 10.9 `tests/api/test_login.py`
| # | Location | Name |
|---|---|---|
| 1 | L:9 | `test_login_accepts_email_variants` |
| 2 | L:21 | `test_login_failures_are_identical` |
| 3 | L:34 | `test_login_matches_accented_email_in_any_unicode_form` |
### 10.10 `tests/api/test_me.py`
| # | Location | Name |
|---|---|---|
| 1 | L:15 | `test_me_returns_the_profile` |
| 2 | L:24 | `test_me_rejects_missing_or_malformed_auth` |
| 3 | L:33 | `test_me_rejects_expired_and_forged_tokens` |
| 4 | L:46 | `test_me_rejects_a_valid_token_for_an_unknown_user` |
| 5 | L:55 | `test_bearer_scheme_is_case_insensitive` |
| 6 | L:62 | `test_alg_none_access_token_is_rejected` |
### 10.11 `tests/api/test_openapi.py`
| # | Location | Name |
|---|---|---|
| 1 | L:21 | `test_openapi_lists_every_v01_route` |
| 2 | L:28 | `test_openapi_documents_idempotency_responses` |
| 3 | L:40 | `test_openapi_documents_transfer_refusals` |
### 10.12 `tests/api/test_refresh.py`
| # | Location | Name |
|---|---|---|
| 1 | L:18 | `test_refresh_rotates_the_pair` |
| 2 | L:29 | `test_reusing_a_rotated_refresh_token_revokes_the_family` |
| 3 | L:41 | `test_reuse_does_not_touch_other_sessions` |
| 4 | L:51 | `test_logout_revokes_the_refresh_token` |
| 5 | L:62 | `test_unknown_refresh_token_is_401` |
| 6 | L:68 | `test_logout_with_a_rotated_token_revokes_the_family` |
| 7 | L:80 | `test_expired_refresh_token_is_rejected` |
### 10.13 `tests/api/test_signup.py`
| # | Location | Name |
|---|---|---|
| 1 | L:11 | `test_signup_creates_user_with_email_key_and_optional_alias` |
| 2 | L:32 | `test_signup_without_alias_has_only_the_email_key` |
| 3 | L:50 | `test_signup_rejects_out_of_bounds_fields` |
| 4 | L:70 | `test_signup_accepts_the_bounds` |
| 5 | L:77 | `test_duplicate_email_is_409_case_insensitive` |
| 6 | L:86 | `test_duplicate_alias_is_409_case_insensitive` |
| 7 | L:96 | `test_signup_starts_with_zero_balance` |
### 10.14 `tests/api/test_statement.py`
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
### 10.15 `tests/api/test_transfers.py`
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
### 10.16 `tests/integration/test_idempotency_service.py`
| # | Location | Name |
|---|---|---|
| 1 | L:24 | `test_release_lets_the_same_key_run_again` |
| 2 | L:40 | `test_fingerprint_ignores_key_order` |
| 3 | L:46 | `test_fingerprint_depends_on_the_route` |
| 4 | L:53 | `test_locked_wallet_shows_the_balance_committed_before_the_lock` |
| 5 | L:70 | `test_a_superseded_lease_cannot_complete_or_release` |
### 10.17 `tests/integration/test_ledger_invariant.py`
| # | Location | Name |
|---|---|---|
| 1 | L:16 | `test_balance_equals_ledger_sum_after_deposits` |
| 2 | L:28 | `test_balance_equals_ledger_sum_after_mixed_sequence` |
### 10.18 `tests/integration/test_migrations.py`
| # | Location | Name |
|---|---|---|
| 1 | L:20 | `test_migrations_backfill_and_downgrade` |
### 10.19 `tests/integration/test_schema.py`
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
### 10.20 `tests/property/test_money_machine.py`
| # | Location | Name |
|---|---|---|
| 1 | L:213 | `test_money_machine` |
### 10.21 `tests/unit/test_clock.py`
| # | Location | Name |
|---|---|---|
| 1 | L:17 | `test_business_date_uses_sao_paulo` |
| 2 | L:21 | `test_system_clock_is_aware_utc` |
### 10.22 `tests/unit/test_config.py`
| # | Location | Name |
|---|---|---|
| 1 | L:12 | `test_settings_read_env_and_keep_token_defaults` |
| 2 | L:23 | `test_settings_reject_a_short_jwt_secret` |
| 3 | L:28 | `test_create_app_exposes_openapi_and_title` |
### 10.23 `tests/unit/test_cursor.py`
| # | Location | Name |
|---|---|---|
| 1 | L:16 | `test_cursor_round_trip_keeps_microseconds_and_tz` |
| 2 | L:36 | `test_decode_cursor_rejects_garbage` |
### 10.24 `tests/unit/test_keys.py`
| # | Location | Name |
|---|---|---|
| 1 | L:15 | `test_normalize_email_trims_and_lowercases` |
| 2 | L:33 | `test_alias_boundaries_and_charset` |
| 3 | L:37 | `test_normalize_alias_trims_and_lowercases` |
| 4 | L:45 | `test_mask_email_keeps_first_char_and_domain` |
| 5 | L:49 | `test_classify_key_routes_by_at_sign` |
| 6 | L:54 | `test_normalize_email_applies_nfc` |
### 10.25 `tests/unit/test_money.py`
| # | Location | Name |
|---|---|---|
| 1 | L:8 | `test_money_constants_match_the_spec` |
### 10.26 `tests/unit/test_retryable.py`
| # | Location | Name |
|---|---|---|
| 1 | L:14 | `test_is_retryable_db_error` |
| 2 | L:20 | `test_other_errors_are_not_retryable` |
### 10.27 `tests/unit/test_security.py`
| # | Location | Name |
|---|---|---|
| 1 | L:22 | `test_password_hash_is_argon2id_and_verifies` |
| 2 | L:29 | `test_access_token_round_trip` |
| 3 | L:34 | `test_access_token_lives_900_seconds` |
| 4 | L:41 | `test_access_token_expires_after_900_seconds` |
| 5 | L:48 | `test_forged_access_tokens_are_rejected` |
| 6 | L:62 | `test_refresh_tokens_are_random_and_only_the_hash_is_derivable` |
