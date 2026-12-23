# ROADMAP.md — Status, Prioritized Backlog and Coordination · pytest-wallet-api-suite

> **Updated:** 2026-12-23 · **How to read:** hot up to `<!-- end-hot -->` — §1 numbers, §2 backlog table (title + 1 line), §3 pointer, §4 multi-session. Cold: §5 body of each item (open with `Grep "#### P1-01"`), §6 request queues (optional; `Grep` the open statuses). Validation and delivery history: `LOGS.md`.

## 1. Status
- **316 tests** (wallet 308 · antifraud 8), 612 executions; branch coverage: wallet 98.81%, antifraud 100%; same source as `PROJECT_CONTEXT.md` §1. <!-- R-COUNT -->
  - By type: unit 40 · integration 31 · API 148 · web 67 · contract 2 · property 1 · fuzz 2 · UI journeys 18 · accessibility 1 · visual 6. <!-- R-COUNT: unit --> <!-- R-COUNT: integration --> <!-- R-COUNT: API --> <!-- R-COUNT: web --> <!-- R-COUNT: contract --> <!-- R-COUNT: property --> <!-- R-COUNT: fuzz --> <!-- R-COUNT: UI journeys --> <!-- R-COUNT: accessibility --> <!-- R-COUNT: visual -->
- Version: **v0.5.0** (PR #18, v0.5 UI) · v0.4.0 (PR #13) · v0.3.0 (PR #9), v0.2.1 (PR #6) and v0.2.0 (PR #4) tagged 2026-12-21; Allure report live on GitHub Pages.
- **Resume here:** P1-06 v0.6 Performance. Two P2-02 points wait for the operator: signup email enumeration, unknown query parameters.
- Active exceptions (disabled, pending validation, intentionally red): none.

---

## 2. Active Prioritized Backlog
> One row per item: priority in the ID (`P0` infra/stability · `P1` pending rule/feature · `P2` continuous improvement), title, 1-line summary and where the body lives (§5, cold). A delivered item leaves this table and becomes ≤ 3 lines in `LOGS.md` §2. Never write investigation notes in this table — they go in §5.

| ID | Item | Summary | Detail |
|---|---|---|---|
| P0-02 | Allure button in the README | portfolio standard (operator, 2026-12-23): one clickable badge to the live report, alone under the summary line | §5 P0-02 |
| P1-06 | v0.6 Performance | Locust with a p95 gate; final test strategy; real bug reports as Issues | §5 P1-06 |
| P1-07 | v1.0 Multi-currency | currencies and FX, rounding proven with Hypothesis; release `v1.0.0` | §5 P1-07 |
| P2-04 | v0.5 review minors | offline "Load older", keyboard focus after updates, 500 on a malformed form | §5 P2-04 |
| P2-03 | v0.4 review minors | keep-alive race, antifraud 422 in OpenAPI, running outside Docker | §5 P2-03 |
| P2-02 | v0.3 review minors | signup email enumeration, fuzz success paths, replay header on refusals, unknown query parameters | §5 P2-02 |

---

## 3. Delivery Log
> Lives in `LOGS.md` §2 (write-only; look up by Grep of issue/PR). New delivery: ≤ 3 lines there, never here.

---

## 4. Uncommitted Changes per Session (multi-session coordination, `AGENTS.md` `[R-MULTI]`)
> When a file is done in the turn, register it here (BEFORE releasing the lock, if the project uses locks — `AGENTS.md` `[R-SKILL]`). Before preparing a commit, read this table and the active locks, if any. Delete a row in the same commit that carries its files (`[R-FRESH]`).

| Session | When (ISO) | Files | Summary |
|---|---|---|---|
| | | | |

---

<!-- end-hot -->

## 5. Backlog Item Details (cold — full body of each ID in table §2)
> Open with `Grep "#### <ID>"`. When updating an item: the body changes here; the §2 table row only if the title/summary changes.

### 🔴 P0 — Infrastructure and stability
#### P0-02 · Allure button in the README
- Request of the operator on 2026-12-23, from `cypress-bdd-suite` (PR #28), where the standard is live. The report itself is already published here: only the README changes.
- Do: put this line alone, right under the summary line (`> **N tests ...`) and before the first `---`; remove the `Allure-live report` badge from the top row:
  `[![Allure Report](https://img.shields.io/badge/Allure%20report-view%20live%20%E2%86%92-FF6A00?style=for-the-badge)](https://kal9941.github.io/pytest-wallet-api-suite/)`
- Same size as the other badges, left aligned: a bigger centered button was refused by the operator.
- Done when: the button opens the live report from the README on GitHub, and `[R-README]` in `AGENTS.md`, if present, describes it.

### 🟡 P1 — Pending rules and features

#### P1-06 · v0.6 Performance
- Locust load profile with a p95 gate in CI; `docs/test-strategy.md` final (risks, pyramid, exit criteria); bug-report Issue template with real findings.

#### P1-07 · v1.0 Multi-currency
- Wallets per currency, FX rates, explicit rounding policy proven with Hypothesis (no money created or lost on conversion); release `v1.0.0`.

### 🟢 P2 — Continuous improvements

#### P2-04 · v0.5 review minors
- "Load older" shows nothing when the network fails: reuse the statement error row.
- After "Load older" and after a deposit the keyboard focus falls to the page: move it to the first new row and to the status message.
- A malformed multipart body on a page route answers 500 instead of 400: `HtmlRoute` also catches the framework's `HTTPException`.

#### P2-03 · v0.4 review minors
- httpx and uvicorn both drop idle connections at 5 s: a reuse at that instant may answer an avoidable 503 (safe, not reproduced). Shorten the client's `keepalive_expiry`.
- The antifraud OpenAPI declares FastAPI's default 422 (`application/json`); the service sends `application/problem+json`.
- Docs: say where `.env` goes and how to start the wallet outside Docker (it is read from the folder the app starts in).

#### P2-02 · v0.3 review minors
- `POST /v1/auth/signup` answers 409 `email_taken` without limit: emails can be enumerated. Options: limit per IP address, or an email-confirmation flow (operator decision).
- The fuzz never gets a success answer from login, refresh, logout and key lookup, and the stateful run does not generate deposits (only the setup makes them): feed real keys/credentials to positive cases, link the deposit.
- `Idempotent-Replayed` is sent on replayed 404/422 refusals, but OpenAPI declares it only on 201.
- Unknown query parameters are ignored (`?limt=5` returns the default page): rejecting them with 422 is a breaking change (operator decision).

