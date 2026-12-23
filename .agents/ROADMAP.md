# ROADMAP.md — Status, Prioritized Backlog and Coordination · pytest-wallet-api-suite

> **Updated:** 2026-12-23 · **How to read:** hot up to `<!-- end-hot -->` — §1 numbers, §2 backlog table (title + 1 line), §3 pointer, §4 multi-session. Cold: §5 body of each item (open with `Grep "#### P1-01"`), §6 request queues (optional; `Grep` the open statuses). Validation and delivery history: `LOGS.md`.

## 1. Status
- **347 tests** (wallet 324 · antifraud 9 · performance 14), 676 executions; branch coverage: wallet 98.84%, antifraud 100%; same source as `PROJECT_CONTEXT.md` §1. <!-- R-COUNT -->
  - By type: unit 55 · integration 32 · API 158 · web 69 · contract 2 · property 1 · fuzz 2 · UI journeys 21 · accessibility 1 · visual 6. <!-- R-COUNT: unit --> <!-- R-COUNT: integration --> <!-- R-COUNT: API --> <!-- R-COUNT: web --> <!-- R-COUNT: contract --> <!-- R-COUNT: property --> <!-- R-COUNT: fuzz --> <!-- R-COUNT: UI journeys --> <!-- R-COUNT: accessibility --> <!-- R-COUNT: visual -->
- Version: **v0.6.1** (review minors) · v0.6.0 (PR #28, v0.6 Performance) · v0.5.1 (PR #24) · v0.5.0 (PR #18) · v0.4.0 (PR #13) · v0.3.0 (PR #9), v0.2.1 (PR #6) and v0.2.0 (PR #4) tagged 2026-12-21; Allure report live on GitHub Pages.
- **Resume here:** P1-07 v1.0 Multi-currency. No review minor is open.
- Active exceptions (disabled, pending validation, intentionally red): none.

---

## 2. Active Prioritized Backlog
> One row per item: priority in the ID (`P0` infra/stability · `P1` pending rule/feature · `P2` continuous improvement), title, 1-line summary and where the body lives (§5, cold). A delivered item leaves this table and becomes ≤ 3 lines in `LOGS.md` §2. Never write investigation notes in this table — they go in §5.

| ID | Item | Summary | Detail |
|---|---|---|---|
| P1-07 | v1.0 Multi-currency | currencies and FX, rounding proven with Hypothesis; release `v1.0.0` | §5 P1-07 |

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

### 🟡 P1 — Pending rules and features

#### P1-07 · v1.0 Multi-currency
- Wallets per currency, FX rates, explicit rounding policy proven with Hypothesis (no money created or lost on conversion); release `v1.0.0`.
- Unknown query parameters answer 422 instead of being ignored (`?limt=5`): a breaking change, decided by the operator on 2026-12-23 for this release. The fuzz then stops excluding `negative_data_rejection`.

### 🟢 P2 — Continuous improvements

- None open.
