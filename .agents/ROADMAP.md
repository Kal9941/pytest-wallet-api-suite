# ROADMAP.md — Status, Prioritized Backlog and Coordination · pytest-wallet-api-suite

> **Updated:** 2026-12-24 · **How to read:** hot up to `<!-- end-hot -->` — §1 numbers, §2 backlog table (title + 1 line), §3 pointer, §4 multi-session. Cold: §5 body of each item (open with `Grep "#### P1-01"`), §6 request queues (optional; `Grep` the open statuses). Validation and delivery history: `LOGS.md`.

## 1. Status
- **462 tests** (wallet 419 · antifraud 9 · performance 17 · security 17), 921 executions; branch coverage: wallet 98.69%, antifraud 100%; same source as `PROJECT_CONTEXT.md` §1. <!-- R-COUNT -->
  - By type: unit 85 · integration 39 · API 204 · web 92 · contract 2 · property 1 · fuzz 2 · UI journeys 30 · accessibility 1 · visual 6. <!-- R-COUNT: unit --> <!-- R-COUNT: integration --> <!-- R-COUNT: API --> <!-- R-COUNT: web --> <!-- R-COUNT: contract --> <!-- R-COUNT: property --> <!-- R-COUNT: fuzz --> <!-- R-COUNT: UI journeys --> <!-- R-COUNT: accessibility --> <!-- R-COUNT: visual -->
- Version: **v1.1.0** (PR #35, v1.1 Security) · v1.0.1 (review minors) · v1.0.0 (PR #32, v1.0 Multi-currency) · v0.6.1 (review minors) · v0.6.0 (PR #28, v0.6 Performance) · v0.5.1 (PR #24) · v0.5.0 (PR #18) · v0.4.0 (PR #13) · v0.3.0 (PR #9), v0.2.1 (PR #6) and v0.2.0 (PR #4) tagged 2026-12-21; Allure report live on GitHub Pages.
- **Resume here:** the plan v0.1 → v1.1 is complete and no other release is planned; only P2-05 is open, and it waits for a Pillow release.
- Active exceptions (disabled, pending validation, intentionally red): none.

---

## 2. Active Prioritized Backlog
> One row per item: priority in the ID (`P0` infra/stability · `P1` pending rule/feature · `P2` continuous improvement), title, 1-line summary and where the body lives (§5, cold). A delivered item leaves this table and becomes ≤ 3 lines in `LOGS.md` §2. Never write investigation notes in this table — they go in §5.

| ID | Item | Summary | Detail |
|---|---|---|---|
| P2-05 | Update Pillow | wait for the release that fixes GHSA-rr9w-vmjp-9cg9, then update the lock | §5 P2-05 |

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

- None open.

### 🟢 P2 — Continuous improvements

#### P2-05 · Update Pillow
- GHSA-rr9w-vmjp-9cg9 (medium, `ImageMath`) affects every version up to 13.0.0, the newest on 2026-12-24. Only the visual tests use Pillow, on PNG files of this project, and never `ImageMath`.
- The operator dismissed the Dependabot alert as "not used" on 2026-12-24, and GitHub does not reopen it: look at the advisory when updating dependencies. Done when `uv.lock` has a fixed version and the visual tests are green.
