# Test Strategy — pytest Wallet API Suite

> **Status:** draft for v0.1.0 (final version in v0.6). Scope of each release: `docs/superpowers/specs/2026-12-21-wallet-api-design.md` §5.

## 1. What is under test

A wallet & transfers API (FastAPI + PostgreSQL 17) built in this repository: signup and login with rotating refresh tokens, Pix-style keys, deposits, transfers and a cursor-paginated statement. Money is integer cents (BRL).

## 2. Risks, ranked

| # | Risk | Impact | Where it can happen | Main defense in v0.1 |
|---|---|---|---|---|
| R1 | **Money created or lost** | balances no longer match reality | transfer, deposit | atomic SQL updates, `balance_cents >= 0` CHECK, invariant test `balance == SUM(ledger)` and `total money == total deposits` |
| R2 | **Money duplicated** (same request applied twice) | double debit/credit | retries, double clicks | v0.1: one transaction per request. **v0.2:** mandatory `Idempotency-Key` + Hypothesis stateful tests |
| R3 | **Auth bypass** | access to another person's money | tokens, sessions | forged/expired/`alg:none` tokens rejected; refresh rotation with reuse detection revoking the family; deleted user → 401 |
| R4 | **Data leak** | personal data exposed | key lookup, statement, errors | lookup returns only name + masked email; statement scoped to the caller; identical 401 for unknown email and wrong password |
| R5 | **Ledger tampering** | history rewritten | any code path | the app's DB role has no UPDATE/DELETE on `ledger_entries` (proven by test) |
| R6 | **Input abuse** | 500s, coercion bugs | every body/query | strict integer amounts (`10.5`, `"100"`, `true` rejected), BIGINT boundary, NUL characters, garbage or out-of-range cursors → 422; any unexpected error → RFC 9457 500 without internals |

## 3. Test pyramid in this repo (v0.1.0)

| Layer | Folder | Tests | Cases | What it proves |
|---|---|---:|---:|---|
| Unit | `tests/unit` | 18 | 42 | pure rules: money limits, key normalization/masking, cursor codec, JWT, Argon2id |
| Integration | `tests/integration` | 7 | 8 | schema guarantees on real Postgres: CHECKs, role grants, migrations at head, ledger invariant |
| API | `tests/api` | 61 | 107 | every route over HTTP against the real app and database: contracts, errors, auth, boundaries |
| **Total** | | **86** | **157** | branch coverage 98.70% (gate: 90%) |

The base is not wide because most rules only mean something with the database (locks, constraints, grants); those run on a real PostgreSQL via Testcontainers, never a mock.

## 4. Techniques per risk

- **Boundary-value analysis** on every limit: deposit 99/100/1 000 000/1 000 001; password 7/8/128/129; alias 2/3/30/31; name 80/81; description 140/141; statement limit 0/1/100/101; transfer amount at the balance, one cent above, at `2^63−1` and `2^63`.
- **Equivalence classes** for input types: integer, integral float (`100.0`), decimal, string, boolean, null; text with NUL; emails in composed and decomposed Unicode (NFC/NFD).
- **Invariant checks** after mixed sequences (R1), queried straight from the database.
- **Negative security tests** (R3/R4): token forgery matrix, refresh reuse, enumeration, masked responses.
- **Stability under concurrent change**: the statement is paginated while new entries arrive; nothing is duplicated or skipped.
- **Property-based testing (v0.2)** and **API fuzzing (v0.3)** extend R1, R2 and R6 beyond hand-picked examples.

## 5. Environments and data

- Each test session starts one `postgres:17-alpine` container, creates the restricted role, runs the Alembic migrations and truncates every table after each DB test — no test depends on another test's data.
- Data is created through the public API (`tests/factories.py`), never with fixed records.
- `docker compose up` runs the same stack for manual checks; CI builds the image and smoke-tests it.

## 6. Entry and exit criteria (every release)

**Entry:** design for the release approved; plan written; previous release tagged.

**Exit:** ruff, ruff format, mypy strict and the docs lint green · full suite green with branch coverage ≥ 90% · no `wip` mark · CI green on `main` (quality, tests, Docker smoke, Allure publish) · README numbers equal to the canonical count · tag `vX.Y.0` with release notes.

## 7. Known limits of v0.1 (by design)

- Concurrency is protected by the transaction and the CHECK constraint only; parallel transfer tests and row locks are v0.2.
- No idempotency keys yet (v0.2); no fuzzing (v0.3); no contract tests between services (v0.4); no UI (v0.5); no load testing (v0.6).
