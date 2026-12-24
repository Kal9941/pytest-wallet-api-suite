# AGENTS.md — Agent Operating Rules · pytest-wallet-api-suite

> **Updated:** 2026-12-24 · **ACF template:** v2.11.0, DEV profile (see the framework's `CHANGELOG.md` before upgrading) · **Stable anchors:** `[R-*]` = rule, `[F-*]` = flow — cite the anchor, never "item N". · **Always-check list:** §0 `[R-CHECK]`.
> **One home per fact:** rules and lessons → this file · system, contracts and inventory → `PROJECT_CONTEXT.md` · status and backlog → `ROADMAP.md` · what already happened → `LOGS.md`.
> **Purpose:** the wallet and antifraud services and their test suites live in this one repo; tests are the product being shown, so `[R-TDD]` applies to every change.
> **How to read:** hot up to `<!-- end-hot -->` (the `init-project-context` skill reads only that); the rest is cold, opened on demand through the **Map** below. Section numbering is preserved on both sides.

## Reading map (on demand)
> **Hot** = everything above `<!-- end-hot -->`. **Cold** = sections below the marker, original numbering; open with `Grep '^#+ <no.>'` → `Read` from that line to the next heading. The "Read when" column is the trigger: no trigger, no read.

| Section (cold) | What it answers | Read when |
|---|---|---|
| §1.2.1 Diagnostic techniques | how to measure before assuming (network, logs, environment) | when opening any investigation; `[F-FAIL]` |
| §1.7 `[R-TOOLS]` | inspection tools and project scripts | before choosing a selector/route/command in a new area |
| §2.3 Failure signatures | what each recurring message/symptom means | `[F-FAIL]`, with the failure log at hand |
| §3.7 `[R-ARCH]` <!-- DEV --> | architecture patterns and implementation lessons per layer | before creating a module/route/component; when reviewing a PR |
| §4.x `[R-UI]` / `[R-DOM]` | how the real system behaves, per screen or domain | the task touches that screen/domain; before assuming behavior |
| §5 `[R-ERR]` | error categories, diagnostic artifacts, reports | when reading a failure log; when changing runner/reporter config |
| §7 `[R-README]` | public README standard: title, badges, section order, author, license | before editing `README.md`; a test count, tool version or CI change |
| `PROJECT_CONTEXT.md` §6+ | business rules, contracts, inventory | see that file's Map |
| `ROADMAP.md` §5 | full body of each backlog item | when picking an item from table §2 (`Grep "#### <ID>"`) |
| §6.2–§6.3 `[R-SKILL]` | project specifics of `update-context` and `pre-commit` | when that skill runs (it opens its own subsection with `Grep '^### 6.2'`, `'^### 6.3'`) |
| `LOGS.md` (Grep by issue/PR/identifier) | what was already validated, how, and what was removed on purpose | (1) operator cites an issue/PR → check before acting; (2) `[F-CREATE]` step 1; (3) a "validated" item is breaking → when/how it was validated; (4) question about what was done; (5) `update-context` before writing |

---

## 0. Core Guidelines — always check `[R-CHECK]`
Operational discipline checklist, valid for **every** turn.

| When | Check |
|---|---|
| First action of every session | `[R-START]`: run `init-project-context` before reading an issue, investigating or editing, even when the operator opens with a direct request |
| Session start | read only the hot part (`[R-SKILL]` §6.1); measure the real state (`git status`, `docker compose ps`, `@pytest.mark.wip` marks in `services/*/tests/`, `performance/tests/` and `security/tests/`) instead of trusting the docs alone |
| Any mention of `update-context` or `pre-commit` | `[R-SKILL-MANUAL]`: they run only when the operator asks; never invoke or offer them on your own |
| Any doubt, choice or confirmation that depends on the operator | `[R-ASK]`: ask through the agent's question tool, objective options with the recommended one first; never a loose question buried in the reply |
| Reading an issue or PR | `[R-READ]`: the body **and every comment**, plus linked PRs; decisions often live in the comments |
| Start of an answer about an issue/task | `[R-ISSUE]`: state the identifier the operator gave in chat; no identifier → ask before acting |
| Before coding | `[R-EVID]`: evidence first (log, error, real code), never guess; `[R-CRIT]`: assess the operator's suggestion before implementing |
| Before changing architecture | `[R-PLAN]`: plan approved by the operator before implementing |
| Running or committing tests | `[R-ONLY]`: never commit an isolation or temporary skip mark; `[R-COUNT]`: canonical count = one per `def test_*` of every type, unit tests included (§1.8) |
| Reporting a test or gate run | `[R-RESULT]`: command + passed / failed / skipped / flaky / not run. Zero tests executed, or fewer than expected, is not a pass |
| Changing, skipping or deleting an existing test | `[R-TESTGUARD]`: only when the requirement changed or the test itself is proven wrong (`[R-CAUSE]`); name the test and the reason in the summary. Never delete, loosen, skip or special-case one to go green; if test and spec conflict, stop and ask |
| Before a destructive or irreversible operation (drop, `reset --hard`, force-push, bulk delete, resource destroy) | `[R-DESTRUCT]`: the operator's OK for that exact target, in **any** environment; look at what will be lost first. An OK for one target does not cover the next. No need to ask when nothing is lost: temporary folders, build output, throwaways this session created, a local database rebuilt from migrations and seed |
| Before writing a function, component, page object, step or helper | `[R-REUSE]`: search for an existing one and extend it; a replacement removes what it replaces in the same change |
| Adding a dependency | `[R-DEPS]`: only if the current stack cannot do it; confirm the exact name in the official registry, pin it, commit the lockfile, name it in the summary |
| Fixing a failure | `[R-DIAG]`: 2 attempts on the same cause or 3 fixes on the same target → stop and ask; `[R-CAUSE]`: real bug × test/environment error |
| Reading or updating a request queue (only if the project exchanges requests with other repositories) | `[R-QUEUE]`: `Grep` the open statuses only (`Status:\*\* (open\|in triage\|in progress\|blocked)`), never read the whole queue; when you handle the closing result of a request **you** opened, add `- **Ack:** YYYY-MM-DD` to its block (never on `blocked`, which is still pending); a closed **and** acknowledged request leaves `ROADMAP.md` and becomes 1 line in `LOGS.md` §1; the docs lint blocks on an acknowledged request left in the queue, on a result of yours left without Ack and on a stale queue summary |
| The project needs anything from another repository (contract, data, fix, test) | `[R-REQOUT]`: open a request in that repository's queue at once (`[R-QUEUE]`); never work around it locally |
| Any turn that touches a `ROADMAP.md` item | `[R-BACKLOG]`: keep it true in the same turn: a delivered item leaves the table for `LOGS.md` §2, an obsolete one is removed with the reason |
| Closing a turn that changed a status, a session row or a file copied from ACF | `[R-FRESH]`: no fact outlives its source. (1) `ROADMAP.md` §1 and the backlog text match what `LOGS.md` just received, then the `Updated` date changes; (2) a §4 row leaves in the commit that carries its files; (3) linter, skills and the ACF version in this header change together. The docs lint blocks on each of them |
| Operator asks for status or a checklist | `[R-CHECKLIST]`: re-read `ROADMAP.md` (and the queues) on disk, never answer from conversation memory |
| Writing or changing a test count anywhere | `[R-COUNT]` §1.8: the line ends with `<!-- R-COUNT -->`; after a change, `Grep 'R-COUNT'` and update every anchored line in the same turn |
| Closing the turn | `[R-SYNC]`: docs synced in the same turn; summary of what was touched (`[R-TOUCHED]`) |
| Writing a comment, commit or doc | `[R-COMMENT]`: English; `[R-COMMIT]`: Conventional Commits, **never** an AI attribution (`Co-Authored-By: Claude …`, "Generated with …") |
| Any `git commit` or push | `[R-COMMITOK]`: only with the operator's express approval for that commit; branch/push policy in §6.3 |
| Before every commit | `[R-PRIVATE]`: no secret, local config, personal data or dump tracked or staged (run the project's privacy check if it has one, §6.3) |

### 0.1 Maintaining this knowledge base `[R-DOC]`
- **Upgrading ACF:** read the framework's `CHANGELOG.md` above this file's version, copy `lint-agents.js`, `skills/` and `guards/`, then change the version in this header, all in the same commit.
- **Single source of truth = `.agents/`.** Other agent rule files (`CLAUDE.md`, `.cursorrules`…) are not project policy; on conflict, `.agents/` wins.
- **Hot × cold:** each file has the `<!-- end-hot -->` marker. Above it, only what changes the next turn's action for any task; below it, lookup via Map/Grep, numbering preserved. A new lesson goes **into the cold section of its topic** (the Map points to it), never into the hot part. Backlog item = 1 row in the `ROADMAP.md` §2 table + body in §5. History goes to `LOGS.md`. Every numbered cold section has its row in the Map, with a "Read when": write or delete both together.
- New lesson = 1 line in the owning section (symptom → cause → rule), dated `YYYY-MM-DD`, with issue/PR. A superseded rule is rewritten in place; never stack "Update (date)" entries.
- **Short lines:** the agent reads line by line. `node .agents/lint-agents.js` (`.agents/lint-agents.js`, called by the `pre-commit` skill) fails on a line over the ceiling, hot part (marker + `[HOT]`) over the per-file ceiling, missing marker, duplicated section numbering, an unfilled `PLACEHOLDER` placeholder, queue drift (`[R-QUEUE]`), a `ROADMAP.md` renumbered without a `**ROADMAP map:**` line, or a skill folder quoted here that does not exist.
- **`LOGS.md`:** §1 = one dated line per event (validation, sign-off, closed request, fix or rule change outside the backlog); §2 = only delivered backlog items, ≤ 3 lines each; §3 = undated or pre-ACF history. Newest first; the lint checks dates, order, size and that a delivered item left the backlog table.
- Generic tool names (Grep, Read, Bash, `node`), never those of a specific IDE.


<!-- DEV -->
### 0.3 DEV profile — always check `[R-CHECK-DEV]`
| When | Check |
|---|---|
| Implementing a feature or a fix | `[R-TDD]`: a fix carries a test **seen failing** before it; a feature has tests for its acceptance criteria and one error path; an authorization change also tests the **denied** path. Run the tests that cover the touched code, not only the new one |
| Writing or changing error handling | `[R-ERRPATH]`: never swallow an error or return a default, mock or placeholder in its place unless the contract says so; a changed handler has a test of its error path |
| Before declaring done or proposing a commit | `[R-GATES]`: `ruff check`, `ruff format --check`, `mypy`, `pytest` with coverage ≥ 90% per service (mypy and pytest run in each `services/<name>`; wallet first, it writes the pact file), `performance` and `security` tests (`uv run --directory <folder> pytest`, mypy there too), the browser suites when a page, its CSS or a route it uses changed (§1.3) and the docs lint green **on the final diff**, reported as `[R-RESULT]`; CI runs the same commands; a red gate is reported, never hidden |
| Changing a contract others consume (API, schema, event, public interface, automation id) | `[R-CONTRACT]`: record it in `PROJECT_CONTEXT.md` and notify the consumers (their queue, `[R-QUEUE]`) in the same turn; a breaking change only with the operator's approval |
| Touching auth, data access, config or secrets | `[R-SEC]`: no secret or key in the repository (git-ignored files only); the client is untrusted, validate at the boundary |
| Validating a flow against data | `[R-REALENV]`: the real development environment, never a mock or assumption; a mock only when the environment is confirmed unreachable |
| Applying to a remote environment | `[R-ENV]`: the shared development environment only after local gates are green; production only on the operator's explicit request. An applied migration is never edited: the fix is a new one |
| Any change to what ships (code, resource, text, build file) | `[R-VERSION]`: bump the version in the same change, by the project's scheme |
| A delivered change needs live validation | `[R-HANDOFF]`: in the same turn, publish an identified build and open a test request in the QA repository's queue (`[R-REQOUT]`), stating what the build did **not** validate |
<!-- /DEV -->

---

## 1. Agent governance

### 1.1 Conduct `[R-GOV]`
| Anchor | Rule |
|---|---|
| `R-EVID` | Before coding: logs, real error, real code. Never guess. Missing input → ask the operator. |
| `R-CRIT` | Critically assess every technical suggestion from the operator; if there is a more robust approach, raise it before implementing. |
| `R-PLAN` | Architecture changes only with explicit approval. Pre-authorized without asking: syncing docs after a change (`[R-SYNC]`). |
| `R-DELTA` | A fix = the smallest delta; refactoring is a separate proposal, never in the same diff as the fix. |
| `R-CAUSE` | Separate system defects from test/environment defects; never force green. |
| `R-ISSUE` | The issue/task identifier is the one the operator states in chat, never inferred from pasted text. |
| `R-COMMIT` | Conventional Commits; **never** an AI attribution (`Co-Authored-By: Claude …`, "Generated with …"). |
| `R-COMMENT` | Comments, docs and commits always in English. |
| `R-INCR` | Discovered a behavior, contract or fragility → record it in `.agents/` in the same turn, in the `[R-DOC]` format. |
| `R-TOUCHED` | Every turn summary lists what was created/changed (file, identifier), without waiting to be asked. |

### 1.2 Diagnostic budget `[R-DIAG]`
| Trigger | Limit | Action when reached |
|---|---|---|
| Same presumed root cause | 2 attempts in a row | stop and escalate |
| Fix attempts on the same target | 3, even with new evidence | ask the operator: continue, rescope or declare unfeasible |
| Expensive investigation (real environment, repeated runs) | state an estimate when starting | proactive check-in when exceeded |
| Reading/searching without a formed hypothesis | 5 to 8 calls per turn | stop, report the executive diagnosis and align |
- Measurement and diagnostic techniques: **§1.2.1**, on demand.

### 1.3 Execution `[R-RUN]`
- `uv run --directory services/<name> pytest <path>::<test>` for one test (Testcontainers starts Postgres; Docker must be running); full suite only on the operator's request or as the final `[R-GATES]` run before declaring done. `docker compose up -d` runs the app stack for manual and UI checks.
- Browser suites run in their own process, never with the rest: `uv run --directory services/wallet pytest tests/ui -m "not visual" --browser chromium` (repeat with `firefox` and `webkit`) and `… -m visual --browser chromium --browser-image`. `--update-baselines` writes the pictures: look at each one, and show changed baselines to the operator before the commit.
- Never edit the operator's configuration files (`.env`, `docker-compose.override.yml`); pass flags on the command line.

### 1.4 Multi-session `[R-MULTI]`
- Not applicable: single session. Before committing, `git status`/`git diff` only.

### 1.5 Documentation sync `[R-SYNC]`
- Created/changed/removed a test → in the same turn: `PROJECT_CONTEXT.md` §1 (counts) and §10 (inventory); every line `Grep 'R-COUNT'` finds (`[R-COUNT]`): `ROADMAP.md` §1, `docs/test-strategy.md`, README summary line, Executive Summary and test distribution table, following `[R-README]` (§7).
- Delivered backlog item → leaves `ROADMAP.md` §2/§5 and becomes ≤ 3 lines in `LOGS.md` §2.
- Closed request (`[R-QUEUE]`: done, refused, passed, failed) → stays in the queue until the requester adds `- **Ack:** YYYY-MM-DD` (so the requester's watcher sees the closing status); then the queue owner moves it to `LOGS.md` §1 as 1 line (`<ID> (<origin>) · <status>: <result>`). `ROADMAP.md` §1 lists only open or unacknowledged requests.
- Change to a skill, hook or agent tool → README (agents section) in the same turn.

### 1.6 Isolation and skip lifecycle `[R-ONLY]`
- Isolation marks in this project: `@pytest.mark.wip` (run with `-m wip`) (e.g. `it.only`/`describe.only`, `@wip`, `test.only`); skip marks: `@pytest.mark.skip`, `@pytest.mark.skipif`, `@pytest.mark.xfail` (e.g. `it.skip`, `@skip`, `test.fixme`).
- A new or changed test runs isolated until the operator says "ok" (sign-off). Then the mark is removed and the sign-off goes to `LOGS.md` §1 (1 line).
- An isolation mark is **never committed**: `pre-commit` blocks on it. While active, it shows in `ROADMAP.md` §1 and as `[ONLY]` in the inventory.
- A skip needs a reason and a re-enable condition, recorded as `[SKIP]` in the inventory and in `ROADMAP.md` §1. Never skip to force green (`[R-CAUSE]`).
- Never add or remove marks that belong to another session or to the operator.

### 1.8 Canonical count `[R-COUNT]`
- Canonical count = static `def test_*` functions. Project choice: the template (v2.6.0) also counts parametrized cases; here they are reported as executions, next to the count.
- **Scope:** every `def test_*` of both services, of `performance/tests` and of `security/tests` is in the total, whatever its type, with one `Subtotal <type>` row per type. The Newman collection, the Locust load and the ZAP scan are not pytest and stay out.
- Executions (per browser, device or mode) may be reported, always labeled as executions, next to the canonical count, with no anchor.
- **Source:** the Total row of `PROJECT_CONTEXT.md` §1. `ROADMAP.md` §1 and the README state the same number.
- **Anchors:** every line that states the total ends with `<!-- R-COUNT -->` (in a table, inside the last cell); one that states the count of a type or folder, with `<!-- R-COUNT: <type> -->`, where `<type>` is the row label in that table (`unit`, `services/wallet/tests/unit`). Valid in any `.md`; the docs lint compares each one with the source. New mention of the count = its anchor in the same edit.
- Never write the count where an anchor cannot go: code blocks, diagrams, `pyproject.toml`. History (`LOGS.md`) keeps the number of its day, with no anchor.
- Recount by Grep whenever a test is created, changed or removed (`[R-SYNC]`).

---

## 2. Canonical flows

### 2.1 Create or change a test `[F-CREATE]`
0. **Check the Map** and open the topic's cold sections before any step.
1. **Does it already exist?** Grep `PROJECT_CONTEXT.md` §10 and `LOGS.md` (something removed/discarded on purpose is not recreated).
2. **"Suggested" contract/behavior** → measure it on the real system before writing.
3. **Write** following §3.
4. **Validate** (`uv run --directory services/<name> pytest <path>::<test>`) → docs `[R-SYNC]`.

### 2.2 Fix a failure `[F-FAIL]`
0. Read the evidence (pytest output with `-ra`, API logs from `docker compose logs api`, the failing request/response). Open the cold sections the Map associates with the symptom before proposing a fix.
1. Classify: environment/infra · contract · logic · test/mock. First step for each category in §2.3.
2. Minimal fix `[R-DELTA]` → validate only the target → report `[R-REPORT]`.

### 2.4 Failure report to the operator `[R-REPORT]`
Required: (1) category; (2) evidence; (3) probable root cause (1 to 3 ranked hypotheses); (4) proposed action; (5) collateral impact. "It seems that…" is forbidden.

---

## 3. Writing standards

### 3.1 Structure `[R-POM]`
- `services/wallet/src/wallet/` (FastAPI: routers → services → repositories, `clients/` for other services), `services/antifraud/src/antifraud/`; neither imports the other. Wallet `tests/` by layer (`unit/`, `integration/`, `api/`, `contract/`, `property/`, `fuzz/`, `web/` for the HTML routes, `ui/` for browsers), shared fixtures in `conftest.py`, data builders in `tests/factories.py`. `performance/`: Locust load, p95 gate and money check of the Compose stack (`gate.py` and `problems()` are pure and tested). `security/`: the ZAP scan and its gate; money always as integer cents.

---

## 6. Project specifics for the skills `[R-SKILL]`
> The `init-project-context`, `update-context` and `pre-commit` skills (`.agents/skills/`) are generic: whatever is specific to this repository lives here, and each skill reads its own subsection before acting.
> **ROADMAP map** (only if `ROADMAP.md` is not numbered like the template, where §2 = backlog table, §4 = uncommitted changes per session, §5 = item details; the lint requires it then): `**ROADMAP map:** backlog table §N · item details §N · session rows §N (or: none, single session) · queues §N`. The skills use these numbers instead of the template's.

### 6.1 `init-project-context`
1. Single session, no tab label.
2. Besides the hot part of the 3 files, read `PROJECT_CONTEXT.md` §10.0 (index, tagged `[HOT]`).
3. In the report: measured state (`docker compose ps`, `@pytest.mark.wip` marks in `services/*/tests/`, `performance/tests/` and `security/tests/`), P0/P1 only by the titles in the `ROADMAP.md` §2 table.
- §6.2–§6.3 live in the cold part: only their skill reads them.

---

<!-- end-hot -->

# On-demand sections (cold) — open through the Map; original numbering preserved

### 6.2 `update-context` (cold: read by the skill itself)
- Counts in `PROJECT_CONTEXT.md` §1 and in every line with an `[R-COUNT]` anchor; inventory in §10.x; README when it has a coverage/architecture section.
- Sign-off/validation → `LOGS.md` §1 (1 line). Delivery → `LOGS.md` §2 (≤ 3 lines).
- Before closing: stop only the containers this session started; `pytest` green on what the session touched; `node .agents/lint-agents.js`.

### 6.3 `pre-commit` (cold: read by the skill itself)
- Environment flags required at commit time: none.
- **Branches:** the main branch is `main` and changes only through a pull request. A large feature (several items or sessions) gets one feature branch that collects the work; everything else is a short branch and its PR at once. Names: `<type>/<short-name>`.
- **Merge policy:** `auto-on-green` (operator, 2026-12-22): the agent merges when CI is green; a PR with no CI check waits for the operator.
- **Merge:** squash, with the PR title as the commit title, and the branch is deleted. Never merge a red PR, one in conflict or one with a pending review or question.
- **Protection of `main`** (GitHub, operator, 2026-12-24): the 11 pull request jobs are required checks, administrators included; no force push, no deletion. Renaming, adding or removing a job in `ci.yml` → update the list there in the same turn, or every PR waits for a check that no longer exists.
- Release: tag `vX.Y.0` after the release PR merges.
- Message: Conventional Commits, English, **never** an AI attribution (`Co-Authored-By: Claude …`, "Generated with …"); single quotes inside the message.
- Blocking checks: `node .agents/lint-agents.js` green; no `@pytest.mark.wip` in `services/*/tests/`, `performance/tests/` and `security/tests/`; `bash .agents/check-private.sh` prints `OK`; `[R-GATES]` green.


### 1.2.1 Measurement and diagnostic techniques `[R-DIAG]` (cold)
- A fuzz run green on the first try proves nothing: count answers per operation and status, undeclare one status and watch it fail, then run `HYPOTHESIS_PROFILE=dev` once (random inputs found what the derandomized `ci` profile did not). 2026-12-21, PR #9.
- Slow suite → run `tests/unit tests/integration`, two halves of `tests/api`, `tests/property`, `tests/fuzz` as parallel processes (each starts its own container), one `COVERAGE_FILE` per part, then `coverage combine` + `coverage report --fail-under=90`. 2026-12-21, PR #9.
- Security scanner green on the first try → count the answers per operation: ZAP with only the OpenAPI document sent 2 requests to transfers, both refused. Feed it valid requests, then plant defects (several in one run) and see each one named. 2026-12-24, PR #35.
- The checkout may change branch under you (another session, 2026-12-21): before a tag or release compare `HEAD` with the merge commit, and tag by SHA.

### 1.7 Inspection tools `[R-TOOLS]`
| Tool | Use |
|---|---|
| `docker compose logs api` · FastAPI `/docs` (OpenAPI) · `pytest -ra -x --lf` | |
| `npx newman@6 run postman/wallet-smoke.postman_collection.json -e postman/local.postman_environment.json` | black-box smoke of the running compose stack; repeatable on the same database |
| `docker compose -f docker-compose.yml -f security/compose.yml up -d --build --wait api`, then `uv run --directory security python scan.py` | ZAP scan, about 2 minutes, on a fresh stack; report in `security/results` |
| `uv run --directory services/wallet pytest tests/fuzz --durations=5` | Schemathesis against the OpenAPI schema; the failure prints a `curl` to reproduce |

### 2.3 Failure signatures (Grep the log/error)
| Symptom | Probable cause |
|---|---|
| antifraud suite: `no pact file` | run `services/wallet` `tests/contract` first |
| Allure total below the pytest total | parametrized `bytes` (or objects with the same `repr`) look equal, and Allure folds the cases as retries; use text parameters. 2026-12-21, v0.4 (330 of 340) |
| Pact `Host mismatch` | `Verifier(..., host="127.0.0.1")` must equal the transport's host |
| every transfer answers 503 `antifraud_unavailable` | antifraud down or `ANTIFRAUD_URL` wrong (the wallet logs the cause); in a test, `create_app` without a `FakeAntifraud` |
| Hypothesis `FlakyStrategyDefinition` in the stateful fuzz | state shared between scenarios; create new users in `setup` |
| Schemathesis `ignored_auth` on a route that does check the token | token injected in `before_call`, so it passes for a generated one; return it from `get_call_kwargs` |
| browser test of a timeout red only on WebKit | a request held by `page.route` never reaches the XHR time limit there; make the live server slow instead. 2026-12-23, v0.5.1 |
| `DeadlockDetectedError` in the `TRUNCATE` of a teardown | a request of the test is still running and queries after the cleanup starts; make its queries before any wait. 2026-12-23, `main` after PR #24 |
| Schemathesis "Undocumented status code" | the route lacks that status in `responses=` (`api/openapi.py` builders), or the answer itself is the bug |
| 400 `bad_request` instead of 422 on a JSON body | the body is not valid UTF-8 or cannot be decoded; malformed but decodable JSON is 422 |
| `SCAN FAILED rules that did not finish` | ZAP skipped a rule by itself or ran out of time; `ascan/view/scanProgress` has the status and time of each rule. One that cannot apply goes to `RULES_OFF` with its reason |
| `docker compose` finds no file under `uv run --directory` | a relative `COMPOSE_FILE` is read from the working directory: give the subprocess `cwd` = the root. 2026-12-24, PR #35 |
| Newman red only at "attempt 6 answers 429" | the stack runs with `security/compose.yml`, where the limits are raised; use the plain one, or `--env-var scan=1` |
| `ruff format --check` red with no Python file changed | ruff also formats Python blocks inside Markdown (plans, docs): run `uv run ruff format` |


<!-- DEV -->
### 3.7 Architecture and implementation lessons `[R-ARCH]`
| Layer / topic | Rule | Why |
|---|---|---|
| OpenAPI errors | build them with `problem_response()`; never `responses={…: {"model": …}}` | `model` documents `application/json`, the app sends `application/problem+json` |
| OpenAPI schema | dicts reused in `responses=` are shared by reference; `install_openapi` ends with a JSON round trip | an edit to one route's response changed the others |
| Authenticated route | call `wallet_of`/`profile` (or another check that the user exists) before answering | a valid token outlives its deleted user by up to 15 min (key lookup leaked names, PR #9) |
| Object by id | put ownership in the SQL `WHERE`, answer the same 404 for "not yours" and "missing" | a 403 or a second code path confirms that the id exists |
| Rate limit | `rate_limit.enforce` in its own committed statement, before the guarded work and before `run_idempotent` | a rollback would forget the hit; a stored 429 would be replayed |
| `IntegrityError` | branch on `db.errors.sqlstate`, re-raise the rest | a blanket `except` turned every constraint violation into 401 |
| Call to another service | outside any transaction or lock, one `asyncio.timeout` for the whole call, `trust_env=False`; an outage is an `AppError` with `stored = False` | httpx timeouts are per read; a stored outage would be replayed for 24 h |
| Pact provider | name the exact file and count its interactions | the verifier passes on an empty folder (spike 2026-12-21) |
| Operational log | `WARNING` or above | the images have no logging setup, `INFO` is never printed |
| CPU work (Argon2) | `in_hash_pool`, after ending the transaction; never inside an `async` function | one login stopped every other request; waiting logins held all 15 connections (#26) |
| Load limits | five runs on the hosted runner, highest p95 × 2; change them only with new measurements | a limit raised to make a red run green proves nothing |
| Request body | inherit from `Body` (`schemas/body.py`), never from `BaseModel` | an ignored field hides a mistake: `curency` moved money in reais |
| Header on every answer | middleware and the handler of unexpected errors | Starlette answers a 500 outside the middlewares |
| ZAP minimums and rules | `security/minimums.py` = one hosted run / 2; a new `/v1` route enters the Newman smoke too; a declared 503 or a 429 is not an attack | a scan that reached nothing would pass |
| Trimming text | pydantic `strip_whitespace`, not `str.strip` | Python also strips control characters: names accepted before were refused |
| Fuzz setup | mint tokens with `create_access_token`; one shared receiver | Argon2 was 69 of the 81 s of the run |
<!-- /DEV -->

## 4. System heuristics `[R-UI]`
### 4.1 Wallet API
- Limits, receipt visibility and contracts: `PROJECT_CONTEXT.md` §6–§8. By-design gaps (signup tells whether an email is registered, up to 30 per address per hour; parallel logins may answer 429): `docs/test-strategy.md` §7.

## 5. Reports, runner and diagnostics `[R-ERR]`
- CI artifacts: `junit-<service>`, `junit-ui-<browser>`, `junit-visual` and `junit-gates` (90 days, as `newman`: the history of each test), `allure-results-<service>`, `pact`, `newman` (JUnit); a failed Docker job prints `docker compose logs api antifraud`. Allure with history on GitHub Pages, published from `main` only.

---

## 7. Public README standard `[R-README]`
> One standard for every repository of @Kal9941 that uses ACF. Changing it means changing it in all of them in the same round, never in one alone. Delete this section only if the project has no public README.

- **Language:** English. A codebase in another language gets a one-line "Language Note" right after the summary line.
- **Title:** `# <emoji> <Project name> — <one-line scope>`. No version in the title: versions live in the Roadmap.
- **Badges** (`style=for-the-badge`, one per line, in this order): (1) live CI status (`img.shields.io/github/actions/workflow/status/<owner>/<repo>/<workflow>.yml?branch=main&label=CI`), only when CI runs on hosted runners — never a static badge that looks like a status; (2) main tool with the version from the manifest; (3) language or runtime; (4) at most 2 differentiators (one with a test count has its `[R-COUNT]` anchor); (5) `AI Governance-ACF` last, linking to `#-ai-agent-governance-agents`.
- **Summary line** under the badges: `> **<N> tests · <M> executions** · <targets> · <one sentence of scope>`. N = canonical count (`PROJECT_CONTEXT.md` §1, `[R-COUNT]`); M only when the suite runs on more than one browser or device. Never "CI green" in text: the badge shows it.
- **Allure button** (operator, 2026-12-23), when the report is published: one clickable badge, the size of the others, left aligned and alone under the summary line, never in the top row; a bigger centered button was refused.
- **Sections, fixed order** (optional ones may be absent, never reordered): `⚡ Executive Summary` → `🔍 Code Tour` → `🏗️ Architecture` → `🧪 Test Distribution` → `🩺 Failure Diagnostics` (optional) → `⚙️ Getting Started` → `🔄 CI/CD` → `🤖 AI Agent Governance (`.agents/`)` → `🔮 Roadmap` (optional) → `👤 Author`. Anything else goes as a `###` inside the closest section.
- **Executive Summary:** table `| Capability | Implementation | Result |`, 5 to 8 rows. Result = a measured fact (count, before → after, threshold) whose source is in `.agents/` or in CI. A number without a measurement is not written.
- **Tone:** facts over adjectives. Never "production-grade", "enterprise-grade", "state-of-the-art", "world-class", "comprehensive", "zero <x>", "self-healing", "ROI".
- **Test Distribution:** one row per spec/feature with its count; the **Total** row equals `PROJECT_CONTEXT.md` §1. The test-by-test inventory stays in `PROJECT_CONTEXT.md`, not in the README.
- **AI Agent Governance:** one paragraph + the 4-file table (`AGENTS.md`, `PROJECT_CONTEXT.md`, `ROADMAP.md`, `LOGS.md`) + the skills and the docs lint command.
- **Author:** the same block, character for character, in every repository of the owner: `**Klismam Monteiro** — QA Automation Engineer` + LinkedIn, GitHub and Email bullets (copy from `playwright-e2e-suite/README.md` § Author). Then one license line that matches the `LICENSE` file (or states that no license is granted).
- **Privacy:** no company, client or product name of a real system, no real URL, host, credential or personal data, no screenshot with real data.
- **Sync (`[R-SYNC]`):** the summary line, the Test Distribution total and any other line with the count carry the `[R-COUNT]` anchor (§1.8); a count change updates all of them in the same turn; the turn summary names any other repository that repeats the number (portfolio index, profile README), never edited from here. Tool version bump → badge. CI change → CI/CD section and badge.
