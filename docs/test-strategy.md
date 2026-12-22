# Test Strategy — pytest Wallet API Suite

> **Status:** draft for v0.3.0 (final version in v0.6). Scope of each release: `docs/superpowers/specs/2026-12-21-wallet-api-design.md` §5.

## 1. What is under test

A wallet & transfers API (FastAPI + PostgreSQL 17) built in this repository: signup and login with rotating refresh tokens, Pix-style keys, deposits, transfers and a cursor-paginated statement. Money is integer cents (BRL).

## 2. Risks, ranked

| # | Risk | Impact | Where it can happen | Main defense (v0.3) |
|---|---|---|---|---|
| R1 | **Money created or lost** | balances no longer match reality | transfer, deposit | atomic SQL updates, ordered `FOR UPDATE` locks, `balance_cents >= 0` CHECK; invariants `balance == SUM(ledger)` and `total money == total deposits` checked after every Hypothesis step |
| R2 | **Money duplicated** (same request applied twice) | double debit/credit | retries, double clicks | mandatory `Idempotency-Key` (answer stored in the money transaction, refusals replayed), 409 for a key in flight; a fencing token (`lease_id`) stops a request that outlived its lease from committing; 20 parallel retries → 1 debit; Hypothesis `retry` rule |
| R3 | **Auth bypass** | access to another person's money | tokens, sessions | forged/expired/`alg:none` tokens rejected; refresh rotation with reuse detection revoking the family; deleted user → 401; a receipt opens only for its two parties (BOLA matrix) |
| R4 | **Data leak** | personal data exposed | key lookup, statement, errors | lookup returns only name + masked email; statement scoped to the caller; identical 401 for unknown email and wrong password; someone else's receipt answers the same bytes as a missing one |
| R5 | **Ledger tampering** | history rewritten | any code path | the app's DB role has no UPDATE/DELETE on `ledger_entries` (proven by test) |
| R6 | **Input abuse** | 500s, coercion bugs | every body/query | strict integer amounts (`10.5`, `"100"`, `true` rejected), BIGINT boundary, NUL characters, garbage or out-of-range cursors → 422; any unexpected error → RFC 9457 500 without internals |
| R7 | **Limit bypass by racing** | more than R$ 5.000 sent in one day | parallel transfers of one sender | daily total read under the sender's lock; parallel test (exactly 5 of 10 pass); midnight boundary 23:59:59 vs 00:00:00 São Paulo |
| R8 | **Brute force and enumeration** | accounts guessed, customers listed | login, key lookup, transfers | limits counted atomically in PostgreSQL: 5 failed logins per email per 15 min, 30 key lookups per user per minute (transfers included); unknown emails throttled the same way; 20 parallel guesses → exactly 5 checked. **Open gap:** signup still reveals registered emails (§7) |
| R9 | **Contract drift** | consumers break on undocumented answers | every route | every status, header and error body declared in OpenAPI; Schemathesis checks real answers against it; Newman exercises the shipped image from outside |

## 3. Test pyramid in this repo (v0.3.0)

| Layer | Folder | Tests | Cases | What it proves |
|---|---|---:|---:|---|
| Unit | `tests/unit` | 26 | 56 | pure rules: money limits, key normalization/masking, cursor codec, JWT, Argon2id, São Paulo business day, retryable DB errors, rate-limit windows |
| Integration | `tests/integration` | 21 | 22 | schema guarantees on real Postgres: CHECKs, role grants, migrations at head, ledger invariant, idempotency reservation and fencing, atomic rate-limit counter, migrations up/down on a dedicated container |
| API | `tests/api` | 131 | 187 | every route over HTTP against the real app and database: contracts, errors, auth, boundaries, idempotency, daily limit, authorization by object, rate limits, parallel requests |
| Property | `tests/property` | 1 | 1 | Hypothesis state machine: random deposits, transfers, retries and clock jumps; invariants after every step |
| Fuzz | `tests/fuzz` | 2 | 2 | Schemathesis: all 12 operations and the linked workflows; hundreds of generated requests per run |
| **Total** | | **181** | **268** | branch coverage 98.73% (gate: 90%) |

Outside pytest, a Newman collection (21 requests, 33 assertions) smokes the Docker image in CI.

The base is not wide because most rules only mean something with the database (locks, constraints, grants); those run on a real PostgreSQL via Testcontainers, never a mock.

## 4. Techniques per risk

- **Boundary-value analysis** on every limit: deposit 99/100/1 000 000/1 000 001; password 7/8/128/129; alias 2/3/30/31; name 80/81; description 140/141; statement limit 0/1/100/101; transfer amount at the balance, one cent above, at `2^63−1` and `2^63`.
- **Equivalence classes** for input types: integer, integral float (`100.0`), decimal, string, boolean, null; text with NUL; emails in composed and decomposed Unicode (NFC/NFD).
- **Invariant checks** after mixed sequences (R1), queried straight from the database.
- **Negative security tests** (R3/R4): token forgery matrix, refresh reuse, enumeration, masked responses.
- **Stability under concurrent change**: the statement is paginated while new entries arrive; nothing is duplicated or skipped.
- **Concurrency testing (v0.2):** requests launched together with `asyncio.gather` against the real database; assertions on invariants and exact counts (e.g. exactly 10 of 20 overdrafts succeed), never on which request won, and no `sleep`. Each race test was proven able to fail by removing the row lock.
- **Property-based testing (v0.2):** a Hypothesis `RuleBasedStateMachine` keeps a model of every balance and day total and compares it with the API after each step. CI uses a bounded, derandomized profile (`HYPOTHESIS_PROFILE=ci`: 25 examples × 30 steps); locally `dev` runs 100 random examples. Rules also resend a key with a different body (→ 422) and check the replay media type. Mutants (no daily limit, no replay, replay without `problem+json`) make it fail.
- **Controllable time:** an injected clock (`FakeClock`) drives key leases (30 s), key expiry (24 h) and São Paulo business days, so boundary tests need no waiting.
- **API fuzzing (v0.3):** Schemathesis generates valid and invalid requests from the OpenAPI schema, for every operation and for workflows over the OpenAPI links (transfer or statement → receipt, for a payer funded in the setup), and checks every answer against the schema. It runs inside pytest with the production rate limits, bounded and derandomized in the `ci` profile. Undeclaring the receipt's 404 makes it fail.
  - **Not reached by the fuzz:** the success answers of login, refresh, logout and key lookup (generated credentials and keys do not exist); the API tests cover them.
  - **Excluded check:** `positive_data_acceptance`. It expects schema-valid input to be accepted, but a business refusal (`insufficient_funds`, `daily_limit_exceeded`) is a correct 422 on valid input. Every other default check is on.
  - **Skipped for one kind of case:** `negative_data_rejection` when the request carries a query parameter the schema does not declare (`?=false`). The API ignores unknown query parameters, as most HTTP APIs do; every declared parameter is still checked.

## 5. Environments and data

- Each test session starts one `postgres:17-alpine` container, creates the restricted role, runs the Alembic migrations and truncates every table after each DB test — no test depends on another test's data.
- Data is created through the public API (`tests/factories.py`), never with fixed records.
- `docker compose up` runs the same stack for manual checks; CI builds the image and smoke-tests it.

## 6. Entry and exit criteria (every release)

**Entry:** design for the release approved; plan written; previous release tagged.

**Exit:** ruff, ruff format, mypy strict and the docs lint green · full suite green with branch coverage ≥ 90% · no `wip` mark · CI green on `main` (quality, tests, Docker smoke, Allure publish) · README numbers equal to the canonical count · tag `vX.Y.0` with release notes.

## 7. Known limits of v0.3.x (by design)

- A request cancelled mid-flight (`asyncio.CancelledError`) does not release its key; the fenced 30 s lease frees it, and the next retry runs again on fresh data. Releasing during cancellation is not reliable, so it is not attempted.
- If storing a refusal fails, the client still gets the real refusal; the key stays `processing` until its lease expires, then a retry decides again.

- A deadlock that still escaped would answer 409 `concurrent_update`; forcing one is not tested (ordered locks make it unreachable in the tested paths).
- Login attempts are counted before the password is checked, so more than 5 logins of one account in flight at once can answer 429 even with the right password.
- Anyone who knows an email can keep its login at 429 by failing on purpose; no limit per IP address exists.
- `POST /v1/auth/signup` answers 409 `email_taken` for a registered email, without authentication or limit, so emails can be enumerated there. Closing it needs a limit per IP address or an email-confirmation flow (backlog P2-02).
- Expired `rate_limits` rows are reused by the same bucket but never purged.
- No contract tests between services (v0.4); no UI (v0.5); no load testing (v0.6).
