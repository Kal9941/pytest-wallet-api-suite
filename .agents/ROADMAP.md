# ROADMAP.md — Status, Prioritized Backlog and Coordination · pytest-wallet-api-suite

> **Updated:** 2026-12-21 · **How to read:** hot up to `<!-- end-hot -->` — §1 numbers, §2 backlog table (title + 1 line), §3 pointer, §4 multi-session. Cold: §5 body of each item (open with `Grep "#### P1-01"`), §6 request queues (optional; `Grep` the open statuses). Validation and delivery history: `LOGS.md`.

## 1. Status
- **0 tests** — no code yet (same source as `PROJECT_CONTEXT.md` §1).
- **Resume here:** P0-01 design approved 2026-12-21 (`docs/superpowers/specs/2026-12-21-wallet-api-design.md`); v0.1 plan `docs/superpowers/plans/2026-12-21-v0.1-foundation.md` (11 tasks, native execution; operator pre-approved one commit + push per task on `main` until Task 9; PR and tag still ask). Next: Task 0 (operator installs uv + starts Docker), then Task 1.
- Active exceptions (disabled, pending validation, intentionally red): none.

---

## 2. Active Prioritized Backlog
> One row per item: priority in the ID (`P0` infra/stability · `P1` pending rule/feature · `P2` continuous improvement), title, 1-line summary and where the body lives (§5, cold). A delivered item leaves this table and becomes ≤ 3 lines in `LOGS.md` §2. Never write investigation notes in this table — they go in §5.

| ID | Item | Summary | Detail |
|---|---|---|---|
| P0-01 | Design doc | domain rules and v0.1 scope written and approved before any code | §5 P0-01 |
| P1-01 | v0.1 Foundation | auth (JWT), deposit, basic transfer, statement; Testcontainers; strict gates; Docker; CI + Allure; strategy draft | §5 P1-01 |
| P1-02 | v0.2 Safe money | `Idempotency-Key`, concurrent transfers with row locks, daily limit; Hypothesis stateful conservation | §5 P1-02 |
| P1-03 | v0.3 Robust API | Schemathesis fuzzing, RFC 9457 errors, authorization (BOLA) tests, Newman smoke | §5 P1-03 |
| P1-04 | v0.4 Microservices | antifraud service, Pact consumer/provider in CI, fail-closed on antifraud timeout | §5 P1-04 |
| P1-05 | v0.5 UI | Jinja2 + HTMX screens; Playwright for Python on 3 browsers, axe-core, visual snapshots | §5 P1-05 |
| P1-06 | v0.6 Performance | Locust with a p95 gate; final test strategy; real bug reports as Issues | §5 P1-06 |
| P1-07 | v1.0 Multi-currency | currencies and FX, rounding proven with Hypothesis; release `v1.0.0` | §5 P1-07 |

---

## 3. Delivery Log
> Lives in `LOGS.md` §2 (write-only; look up by Grep of issue/PR). New delivery: ≤ 3 lines there, never here.

---

## 4. Uncommitted Changes per Session (multi-session coordination, `AGENTS.md` `[R-MULTI]`)
> When a file is done in the turn, register it here (BEFORE releasing the lock, if the project uses locks — `AGENTS.md` `[R-SKILL]`). Before preparing a commit, read this table and the active locks, if any. Once the commit is out, delete the rows it covers.

| Session | When (ISO) | Files | Summary |
|---|---|---|---|
| | | | |

---

<!-- end-hot -->

## 5. Backlog Item Details (cold — full body of each ID in table §2)
> Open with `Grep "#### <ID>"`. When updating an item: the body changes here; the §2 table row only if the title/summary changes.

### 🔴 P0 — Infrastructure and stability

#### P0-01 · Design doc
- Origin: profile review 2026-12-21 — cover the gaps of a mid-level international QA profile, basic → advanced across releases.
- Decided (operator, 2026-12-21): domain wallet & transfers, BRL only until v1.0; one repo (wallet API + antifraud service + UI + tests); ACF DEV profile; tools in `PROJECT_CONTEXT.md` §2; release plan = P1-01…P1-07, each a GitHub tag with green CI.
- Output: `docs/superpowers/specs/2026-12-21-wallet-api-design.md` (domain rules + v0.1 scope), approved before P1-01.

### 🟡 P1 — Pending rules and features

#### P1-01 · v0.1 Foundation
- Signup/login (JWT), deposit, transfer (insufficient balance, self-transfer, non-positive amount refused), paginated immutable statement; money as integer cents.
- Testcontainers Postgres per session; unit + API tests test-first; ruff + mypy strict + coverage ≥ 90% + pre-commit; Docker image + compose; GitHub Actions; Allure on GitHub Pages; `docs/test-strategy.md` draft.

#### P1-02 · v0.2 Safe money
- Mandatory `Idempotency-Key` (same key + same body → same result, one debit; same key + other body → 422); concurrent transfers serialized with `SELECT … FOR UPDATE`; daily limit.
- Hypothesis `RuleBasedStateMachine`: total money in the system is conserved and no balance goes negative across random operation sequences; asyncio race tests.

#### P1-03 · v0.3 Robust API
- Schemathesis against the OpenAPI schema in CI; errors as RFC 9457 problem details; authorization tests (no access to another user's wallet or statement); Postman collection run by Newman as smoke.

#### P1-04 · v0.4 Microservices
- Antifraud FastAPI service consulted before each transfer; Pact consumer tests (wallet) and provider verification (antifraud) in CI; antifraud timeout/outage → transfer refused (fail closed), never approved blindly.

#### P1-05 · v0.5 UI
- Jinja2 + HTMX screens (login, balance, transfer, statement) with stable test ids; Playwright for Python on Chromium, Firefox and WebKit; axe-core checks; visual snapshots on one fixed platform.

#### P1-06 · v0.6 Performance
- Locust load profile with a p95 gate in CI; `docs/test-strategy.md` final (risks, pyramid, exit criteria); bug-report Issue template with real findings.

#### P1-07 · v1.0 Multi-currency
- Wallets per currency, FX rates, explicit rounding policy proven with Hypothesis (no money created or lost on conversion); release `v1.0.0`.

### 🟢 P2 — Continuous improvements

