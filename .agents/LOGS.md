# LOGS.md — Validation and Delivery Changelog · pytest-wallet-api-suite

> **Write-only:** never read at session start; look up by `Grep` of issue, PR, identifier (`P1-01`, `test_transfer_is_idempotent`) or date. Writing rules in `AGENTS.md` §0.1 `[R-DOC]` and §6.2.
> **Read triggers (`AGENTS.md` Map):** (1) operator cited an issue/PR → `Grep` the number before acting: already validated? partially covered? (2) `[F-CREATE]` step 1 → something removed/discarded on purpose is not recreated; (3) an item documented as validated is breaking → on what date and how it was validated, with what caveat; (4) question about what was done in an issue/session; (5) `update-context` before writing → complete the existing entry, do not duplicate it.

> **What goes where:** §1 = one line per event (validation, sign-off, revalidation, closed request `[R-QUEUE]`, fix or rule change outside the backlog) · §2 = only delivered **backlog items** (≤ 3 lines; detail stays in the PR/commit) · §3 = undated or pre-ACF history. Every §1/§2 entry starts with `- YYYY-MM-DD`, newest first; lines ≤ 600 characters (the lint checks all of it).

## 1. Validations and increments
> One line per event, most recent first: `- <YYYY-MM-DD> (<session>) · <file/identifiers> · Issue/PR · result`. Closed request: `- <YYYY-MM-DD> (<session>) · <ID> (<origin>) · — · <done/refused/passed…>: <result in one sentence>`.
- 2026-12-24 (v1.1) · `security/gate.py`, `security/scan.py`, `performance/money.py` · PR #35 · independent review: 1 critical, 3 important, none in the product, all fixed before the merge: money check without its Compose file on CI, minimums met by the smoke alone, a 503 counted as an attack, a disabled ZAP script unnoticed.
- 2026-12-24 (session) · GitHub settings · operator request · Dependabot alerts on; Pillow alert dismissed as not used (P2-05); `ZAP scan + money check` is the 11th required check; description and website of the repository updated; 9 merged branches deleted.
- 2026-12-23 (session) · `docker-compose.yml`, `api/errors.py` · review minors of v1.0 · `up --wait api` returned before the API answered (first request failed 2 of 2 times): it now has a healthcheck (200 in 2 of 2, `unhealthy` with the database down); the refusal of a conversion without money no longer says "transfer".
- 2026-12-23 (session) · `test_load_older_says_when_it_fails[silence]` · CI of `main` after PR #24 · red on Firefox by a race between the slow request and the cleanup, not by the product; it now reads before waiting, 6 of 6 green on each browser.
- 2026-12-23 (acf) · `.agents/`, `AGENTS.md`, `.claude/settings.json`, CI · operator request · ACF v2.11.0: `check-tests.js` runs on CI as a warning, context warning above 200k tokens, root `AGENTS.md` that points to `.agents/`; no test changed.
- 2026-12-23 (acf) · `.agents/`, `README.md`, `docs/test-strategy.md` · operator request · ACF v2.10.0: test count recounted in the code (316, unchanged), subtotal per type in `PROJECT_CONTEXT.md` §1, `R-COUNT` anchors in every line that states it; no test changed.
- 2026-12-22 (acf) · `.agents/` · operator request · ACF v2.9.0: the lint requires a Reading map row for each cold section and counts `[HOT]` in backticks; guard, watcher and `pre-commit` fixes.
- 2026-12-22 (acf) · `.agents/`, `.github/` · operator request · ACF v2.8.0: merge policy `auto-on-green`, `main` only through squash PRs, commit messages checked on CI; sibling repositories renamed.
- 2026-12-22 (acf) · `.agents/` · operator request · ACF v2.7.0: `ask-destructive.js` no longer asks when nothing is lost (temporary folders, build output, local database reset, text); `[R-DESTRUCT]` and `[R-QUEUE]` adjusted; docs lint green.
- 2026-12-21 (v0.4) · `test_antifraud_url_must_be_an_http_url`, Pact interactions 3 → 4 · PR #13 · independent review: 0 critical, 0 important; fixed before merge: empty or malformed `ANTIFRAUD_URL` accepted, lowered first-transfer limit not caught by the contract, pytest badge; the rest is P2-03.
- 2026-12-21 (acf) · `.agents/` · operator request · ACF v2.6.0: new common rules (`[R-RESULT]`, `[R-TESTGUARD]`, `[R-DESTRUCT]`, `[R-REUSE]`, `[R-DEPS]`), profile rules revised, `guards/` added; docs lint green.
- 2026-12-21 (v0.3) · `test_deleted_user_cannot_look_up_keys` · PR #9 · independent review: 0 critical; fixed before merge: a deleted user's token resolved keys, signup enumeration undocumented; the rest is P2-02.
- 2026-12-21 (acf) · `.agents/` · operator request · ACF v2.5.0: linter and skills from the templates, new `[R-FRESH]`; docs lint green.
- 2026-12-21 (session) · `.agents/` · — · ACF v2.4.0 adopted, DEV profile (QA blocks and request queues removed); skills: init-project-context, update-context, pre-commit; docs lint green.

## 2. Executive Delivery Log (most recent first)
> A delivered backlog item becomes ≤ 3 lines here: `- <YYYY-MM-DD> · <ID> <title> · PR/commit · result`, plus at most 2 indented lines of coverage — `AGENTS.md` `[R-SYNC]`. The lint fails while the ID is still in the `ROADMAP.md` backlog table.
- 2026-12-24 · P1-08 v1.1 Security · PR #35, tag v1.1.0 · 462 tests / 921 executions; unknown body fields answer 422, two headers on every answer, OWASP ZAP on all 14 operations fed by the Newman smoke, 31 requests / 54 assertions
  the standard ZAP scan was green and never attacked a transfer; the path of the URL is off in ZAP by default; a misspelled `curency` used to deposit in reais
  proved red: headers off, SQL built from text, a quote that answers 500, an operation out of the smoke, one cent changed by hand, ZAP not started.
- 2026-12-24 · README for international recruiters · PR #34 · shorter opening, two screens, bugs table, six files to start with, a tested outage demo; reviewed by a subagent; slowest CI job corrected to 5 minutes.
- 2026-12-23 · P1-07 v1.0 Multi-currency · PR #32, tag v1.0.0 · 438 tests / 875 executions; wallets in BRL, USD and EUR, quotes held 60 s, conversions with four ledger entries, one daily limit in reais, pages by currency, load and money check per currency
  breaking: unknown query parameters answer 422 (the fuzz no longer excludes them); rounding, limit and lock guards proved by mutation; screens approved by the operator before their code.
- 2026-12-23 · P2-02, P2-03, P2-04 review minors · tag v0.6.1 · 347 tests / 676 executions; 30 signups per IP address per hour, keyboard focus after "Load older" and a deposit, idle antifraud connections dropped at 2 s, fuzz with real credentials and deposits, run outside Docker documented and rehearsed
  `main` protected on GitHub (10 required checks, administrators included); unknown query parameters go to v1.0 as a 422 (operator).
- 2026-12-23 · P1-06 v0.6 Performance · PR #28, tag v0.6.0 · 338 tests / 657 executions; Locust load with a p95 limit per route and a money check on every pull request, final test strategy, bug form, Issues #26, #27, #29, #30
  Argon2 off the event loop: p95 of the balance 170 → 26–37 ms on the same type of runner; logins wait with no connection held; signup name limit counts what was sent
  proved red: old hashing on the runner, API stopped, one balance changed by hand, used database.
- 2026-12-23 · v0.5.1 review minors · PR #24, tag v0.5.1 · 320 tests / 631 executions; unreadable form → 400 page, "Load older" says when it fails, `Idempotent-Replayed` declared on 404/422 of transfers, antifraud 422 declared as `application/problem+json`
  each fix seen failing first; the 500 case of "Load older" put a whole error page inside the table (found by the new test). Still open: keyboard focus, keep-alive race, docs outside Docker, fuzz success paths and the two operator decisions.
- 2026-12-23 · P0-02 Allure button in the README · branch docs/allure-button · one badge to the live report alone under the summary line, as in the sibling repositories; top-row badge and inline link removed, `[R-README]` describes it.
- 2026-12-22 · P1-05 v0.5 UI · PR #18, tag v0.5.0 · 316 tests / 612 executions; Jinja2 + HTMX pages inside wallet-service, over the same money code as `/v1`
  journeys on Chromium, Firefox and WebKit, axe-core WCAG 2.2 AA on 12 screens × 2 sizes, 14 visual baselines on a pinned browser image (approved by the operator)
  proved by mutation: origin check, `no-store`, error swap, idempotency key per send, label, lime color, diff limit; independent review: 1 critical, 5 important, all fixed before the PR (home broken by a name of control characters; a 502, a crash or a repeated Esc could lead to a second payment); the rest is P2-04.
- 2026-12-21 · P1-04 v0.4 Microservices · PR #13, tag v0.4.0 · 217 tests / 340 executions; repo split into `services/wallet` and `services/antifraud` (uv workspace)
  fail-closed antifraud client (2 s total deadline), 422 `transfer_denied`, 503 `antifraud_unavailable` with the key released; Pact consumer + provider in CI; Newman 36 assertions on both images
  proved by mutation: call under the lock, per-read timeout, env proxy, renamed reason, moved threshold, missing pact file; live outage on compose: 503 in 2.06 s, then the same key completed once.
- 2026-12-21 · P1-03 v0.3 Robust API · PR #9, tag v0.3.0 · 181 tests / 268 executions, branch coverage 98.73%; receipt with BOLA matrix, PostgreSQL rate limits, Schemathesis (stateless + stateful), Newman 33 assertions on compose
  contract gaps closed: undocumented 400 on a non-UTF-8 body (Schemathesis spike), dropped `Allow` on 405 (code reading); fuzz finding kept by design: unknown query parameters are ignored (narrow skip in the strategy).
- 2026-12-21 · P2-01 v0.2.1 review minors, second round · PR #9 · FK-only 401, transfer replay byte check, Problem schema, no shared OpenAPI dicts.
- 2026-12-21 · v0.2.1 review minors · branch fix/v0.2.1-minors + release PR · 137 tests / 217 executions, coverage 97.88%; true refusal when storing fails, 401 for deleted users, byte-identical replays (0003),
  OpenAPI idempotency responses, migration up/down test, Hypothesis checks replay media type and key reuse.
- 2026-12-21 · P1-02 v0.2 Safe money · branch feat/v0.2-safe-money + release PR · 129 tests / 208 executions, branch coverage 97.85%; Idempotency-Key (2-step reservation + lease fencing), ordered FOR UPDATE locks, São Paulo daily limit
  proofs: parallel-request suite (mutation-checked) + Hypothesis state machine (catches no-limit and no-replay mutants); v0.1 minors closed (bearer case, long cursor, logout reuse, ruff hook).
- 2026-12-21 · P1-01 v0.1 Foundation · commits 4981682..840007d + release PR · 86 tests / 157 executions, branch coverage 98.70%, CI 4/4 green; final review fixes: RFC 9457 500 handler, out-of-range cursor, NUL inputs, NFC emails (quality, pytest on Testcontainers, Docker smoke, Allure publish).
  auth (Argon2id, JWT 15 min, rotating refresh + reuse detection), deposits, Pix-style keys, transfers, cursor statement, RFC 9457 errors, restricted DB role.
- 2026-12-21 · P0-01 Design doc · 8f61092 · design approved (domain rules, v0.1 scope, 7 releases).

## 3. Historical notes
> Free form: project creation, migrations, history from before this log (no date required).
- Repository created 2026-12-21 after a profile review: a Python/pytest portfolio repo for the gaps of a mid-level international QA profile (see `ROADMAP.md` P0-01).
