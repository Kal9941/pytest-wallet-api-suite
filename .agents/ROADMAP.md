# ROADMAP.md — Status, Prioritized Backlog and Coordination · pytest-wallet-api-suite

> **Updated:** 2026-12-21 · **How to read:** hot up to `<!-- end-hot -->` — §1 numbers, §2 backlog table (title + 1 line), §3 pointer, §4 multi-session. Cold: §5 body of each item (open with `Grep "#### P1-01"`), §6 request queues (optional; `Grep` the open statuses). Validation and delivery history: `LOGS.md`.

## 1. Status
- **137 tests** — unit 22 · integration 16 · API 98 · property 1 (217 executions; branch coverage 97.88%; same source as `PROJECT_CONTEXT.md` §1).
- Version: **v0.2.1** tagged 2026-12-21 (PR #6, v0.2 review minors) · v0.2.0 tagged 2026-12-21 (PR #4); Allure report live on GitHub Pages.
- **Resume here:** P1-03 v0.3 Robust API — design doc first, then its plan.
- Active exceptions (disabled, pending validation, intentionally red): none.

---

## 2. Active Prioritized Backlog
> One row per item: priority in the ID (`P0` infra/stability · `P1` pending rule/feature · `P2` continuous improvement), title, 1-line summary and where the body lives (§5, cold). A delivered item leaves this table and becomes ≤ 3 lines in `LOGS.md` §2. Never write investigation notes in this table — they go in §5.

| ID | Item | Summary | Detail |
|---|---|---|---|
| P2-01 | v0.2.1 review minors | 5 deferred findings of the v0.2.1 review: narrow the reservation IntegrityError, byte test on the transfer replay, pre-0003 rows, OpenAPI Problem schema/Retry-After/401, shared OpenAPI dicts | §5 P2-01 |
| P1-03 | v0.3 Robust API | design approved 2026-12-21; next session: plan + execute (receipt + BOLA, rate limits, Schemathesis, Newman; P2-01 first) | §5 P1-03 |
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


### 🟡 P1 — Pending rules and features

#### P1-03 · v0.3 Robust API
- **Status:** design approved 2026-12-21 → `docs/superpowers/specs/2026-12-21-v0.3-robust-api-design.md`. **Next session:** write the implementation plan (writing-plans), then execute; P2-01 is its first task. Decided: receipt `GET /v1/transfers/{id}` (404 for others), statement gains `transfer_id`, Postgres rate limits on login/key lookup (transfers consume the lookup bucket), Schemathesis in pytest (stateful, inside the coverage gate), Newman on compose.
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

#### P2-01 · v0.2.1 review minors
- `services/idempotency.py` reserve: `except IntegrityError` turns any future CHECK/unique violation into 401 — narrow to the FK sqlstate `23503` and re-raise the rest.
- No byte-identity assertion on the transfer 201 replay (`r2.content == r1.content` in `test_transfer_replay_moves_money_once`); the deposit one passed even with JSONB.
- Rows stored before migration 0003 replay with JSONB key order for up to 24 h after deploy (same JSON, not same bytes) — note it in the 0003 docstring/release notes.
- OpenAPI: `application/problem+json` content has no schema, `Retry-After` is not a declared header on 409, 401 is not listed on the money routes (Schemathesis in v0.3 will accept any body there).
- `_PROBLEM` / `_REPLAYED_HEADER` dicts are shared by reference in the generated OpenAPI schema.

