# Test Strategy — pytest Wallet API Suite

> **Status:** final, for v1.1.0. Scope of each release: `docs/superpowers/specs/2026-12-21-wallet-api-design.md` §5.

## 1. What is under test

Two services built in this repository. **wallet-service** (FastAPI + PostgreSQL 17): signup and login with rotating refresh tokens, Pix-style keys, deposits, transfers and a cursor-paginated statement. Money is integer cents, in a wallet per currency (BRL, USD, EUR), with conversions at a quoted price. It also serves the web pages (Jinja2 + HTMX). **antifraud-service** (FastAPI, stateless): two risk rules that the wallet consults before every transfer.

## 2. Risks, ranked

| # | Risk | Impact | Where it can happen | Main defense |
|---|---|---|---|---|
| R1 | **Money created or lost** | balances no longer match reality | transfer, deposit | atomic SQL updates, ordered `FOR UPDATE` locks, `balance_cents >= 0` CHECK; invariants `balance == SUM(ledger)` and `people + house == deposits`, in each currency, checked after every Hypothesis step |
| R2 | **Money duplicated** (same request applied twice) | double debit/credit | retries, double clicks, Back, lost answers | mandatory `Idempotency-Key` (answer stored in the money transaction, refusals replayed), 409 for a key in flight; a fencing token (`lease_id`) stops a request that outlived its lease from committing; 20 parallel retries → 1 debit; Hypothesis `retry` rule |
| R3 | **Auth bypass** | access to another person's money | tokens, sessions | forged/expired/`alg:none` tokens rejected; refresh rotation with reuse detection revoking the family; deleted user → 401; a receipt opens only for its two parties (BOLA matrix) |
| R4 | **Data leak** | personal data exposed | key lookup, statement, errors | lookup returns only name + masked email; statement scoped to the caller; identical 401 for unknown email and wrong password; someone else's receipt answers the same bytes as a missing one |
| R5 | **Ledger tampering** | history rewritten | any code path | the app's DB role has no UPDATE/DELETE on `ledger_entries` (proven by test) |
| R6 | **Input abuse** | 500s, coercion bugs | every body/query | strict integer amounts (`10.5`, `"100"`, `true` rejected), BIGINT boundary, NUL characters, garbage or out-of-range cursors → 422; any unexpected error → RFC 9457 500 without internals |
| R7 | **Limit bypass by racing** | more than R$ 5.000 sent in one day | parallel transfers of one sender | daily total in reais over all currencies, read under the locks of all the sender's wallets; parallel tests in one currency (exactly 5 of 10 pass) and in three; midnight boundary 23:59:59 vs 00:00:00 São Paulo |
| R8 | **Brute force and enumeration** | accounts guessed, customers listed | login, key lookup, transfers | limits counted atomically in PostgreSQL: 5 failed logins per email per 15 min, 30 key lookups per user per minute (transfers included), 30 signups per IP address per hour; unknown emails throttled the same way; 20 parallel guesses → exactly 5 checked. **What is left:** signup still tells whether one email is registered, up to that limit (§7) |
| R9 | **Contract drift** | consumers break on undocumented answers | every route | every status, header and error body declared in OpenAPI; Schemathesis checks real answers against it; Newman exercises the shipped image from outside; Pact covers the contract between the services |
| R10 | **Dependency failure** (antifraud slow, down or wrong) | a transfer approved blindly, made twice, or blocked for 24 h by a stored outage | every transfer | fail closed: only a valid `approved` within 2 s lets money move; an outage answers 503 and frees the key, so the same key completes once later; asked with no lock or transaction open; tested against a real server that refuses, stalls, drips, redirects and answers garbage |
| R11 | **Session stolen or request forged through the browser** | someone else moves the money | pages, forms, cookie | HttpOnly + SameSite=Lax cookie that scripts cannot read and `/v1` does not accept; every POST checks `Origin`; CSP without inline code; `no-store`, so Back after logout shows nothing; server-side revocation at logout |
| R12 | **Slow, or wrong, when many people use it at once** | payments time out; a retry storm on top of a slow API | CPU work on the event loop, exhausted database connections, lock waits | password hashing in two worker threads, waiting with no connection held; one minute of load on every pull request with a p95 limit per route; every balance and operation checked in the database afterwards |
| R13 | **Money lost or gained in rounding, or a price that was not shown** | cents appear or vanish; people pay another price | quotes, conversions, rate changes | integers only, one division, rounded down, the remainder stored and checked by the database; the house on the other side of every conversion; the quote fixes the price, expires at 60 seconds and works once (unique `quote_id`) |

## 3. Test pyramid in this repo (v1.1.0)

| Layer | Where (`services/…`) | Tests | Cases | What it proves |
|---|---|---:|---:|---|
| Unit | `wallet/tests/unit`, `antifraud/tests`, `/performance/tests`, `/security/tests` | 85 | 187 | pure rules: money limits, rounding and rates, keys, cursor codec, JWT, Argon2id, São Paulo business day, rate-limit windows, settings, typed amounts and dates of the pages; the antifraud rules at their boundaries; no service imports the other; the p95 gate, the money check and the gate of the security scan <!-- R-COUNT: unit --> |
| Integration | `wallet/tests/integration` | 39 | 63 | schema guarantees on real Postgres, migrations, the upgrade of a v0.6 database with money, idempotency and fencing, atomic rate-limit counter; the antifraud client against a misbehaving server <!-- R-COUNT: integration --> |
| API | `wallet/tests/api`, `antifraud/tests` | 204 | 314 | every route over HTTP: contracts, errors, auth, boundaries, currencies, quotes and conversions, idempotency, limits, unknown query parameters and body fields, security headers, parallel requests, denial, outage and recovery, logins at once <!-- R-COUNT: API --> |
| Web | `wallet/tests/web` | 92 | 173 | the HTML routes over HTTP: session, origin check, headers, field errors, which outcomes keep the key <!-- R-COUNT: web --> |
| Contract | `wallet/tests/contract`, `antifraud/tests` | 2 | 2 | Pact, consumer and provider <!-- R-COUNT: contract --> |
| Property | `wallet/tests/property` | 1 | 1 | Hypothesis state machine: random deposits, transfers, quotes, conversions, rate changes, retries and clock jumps; invariants after every step <!-- R-COUNT: property --> |
| Fuzz | `wallet/tests/fuzz` | 2 | 2 | Schemathesis: all 14 wallet operations and the linked workflows <!-- R-COUNT: fuzz --> |
| UI journeys | `wallet/tests/ui` | 30 | 117 | 39 cases on each of 3 browsers: main journeys, conversions, impatience and failures, keyboard, phone, clean console <!-- R-COUNT: UI journeys --> |
| Accessibility | `wallet/tests/ui` | 1 | 34 | axe-core on 17 screens and states × 2 sizes <!-- R-COUNT: accessibility --> |
| Visual | `wallet/tests/ui` | 6 | 28 | 22 baselines and the comparison itself <!-- R-COUNT: visual --> |
| **Total** | wallet 419 · antifraud 9 · performance 17 · security 17 | **462** | **921** | branch coverage: wallet 98.69%, antifraud 100% (gate: 90% each) <!-- R-COUNT --> |

Outside pytest, against the Docker images in CI: a Newman collection (31 requests, 54 assertions), one minute of Locust load and an OWASP ZAP scan.

**When each layer runs:** lint, types and docs before every commit; every layer on every pull request and again on `main`, which also publishes the report. Nothing is left for a nightly run: the slowest job takes about 5 minutes.

The base is not wide because most rules only mean something with the database (locks, constraints, grants); those run on a real PostgreSQL via Testcontainers, never a mock.

## 4. Techniques per risk

- **Boundary-value analysis** on every limit: deposit 99/100/1 000 000/1 000 001; password 7/8/128/129; alias 2/3/30/31; name 80/81; description 140/141; statement limit 0/1/100/101; transfer amount at the balance, one cent above, at `2^63−1` and `2^63`.
- **Equivalence classes** for input types: integer, integral float (`100.0`), decimal, string, boolean, null; text with NUL; emails in composed and decomposed Unicode (NFC/NFD).
- **Invariant checks** after mixed sequences (R1), queried straight from the database.
- **Negative security tests** (R3/R4): token forgery matrix, refresh reuse, enumeration, masked responses.
- **Stability under concurrent change**: the statement is paginated while new entries arrive; nothing is duplicated or skipped.
- **Concurrency testing (v0.2):** requests launched together with `asyncio.gather` against the real database; assertions on invariants and exact counts (e.g. exactly 10 of 20 overdrafts succeed), never on which request won, and no `sleep`. Each race test was proven able to fail by removing the row lock.
- **Property-based testing (v0.2):** a Hypothesis `RuleBasedStateMachine` keeps a model of every balance and day total and compares it with the API after each step. CI uses a bounded, derandomized profile (`HYPOTHESIS_PROFILE=ci`: 25 examples × 30 steps); locally `dev` runs 100 random examples. Rules also resend a key with a different body (→ 422) and check the replay media type. Mutants (no daily limit, no replay, replay without `problem+json`) make it fail.
- **Rounding (v1.0):** Hypothesis proves the policy on the pure functions: `from × rate == to × rate + remainder` exactly, never above the exact value, less than one cent below it, more money never gives less, a round trip never gains. The state machine then checks each stored conversion against its quote, entry by entry. Mutants (rounding up, rounding twice through reais, the rate of the moment instead of the quote's, a limit per wallet) make the suite fail.
- **Controllable time:** an injected clock (`FakeClock`) drives key leases (30 s), key expiry (24 h) and São Paulo business days, so boundary tests need no waiting.
- **Contract testing (v0.4):** the wallet's consumer test drives the real HTTP client against a Pact mock and writes the contract (for each rule, the highest amount approved and the first one denied); the antifraud suite replays it against the real service. The fake used by the other wallet tests answers with the same objects. A renamed reason code, a moved threshold or a missing file makes the provider test fail; it also counts the interactions, because the verifier accepts an empty contract.
  - **No Pact Broker:** both sides change in the same commit, so there is no "which version is deployed?" to answer. A broker with `can-i-deploy` pays off once the services live in separate repositories or deploy separately.
- **Failure injection (v0.4):** a real local server refuses connections, stays silent, drips one byte at a time, redirects, and answers wrong statuses or bodies. Mutants (per-read timeout only, proxy taken from the environment, call made under the lock) make the tests fail.
- **API fuzzing (v0.3):** Schemathesis generates valid and invalid requests from the OpenAPI schema, for every operation and for workflows over the OpenAPI links (deposit → statement, transfer or statement → receipt, quote → conversion, for a payer funded in the setup), and checks every answer against the schema. It runs inside pytest with the production rate limits (except the one on signups, because it creates an account per case), bounded and derandomized in the `ci` profile. Undeclaring the receipt's 404 makes it fail.
  - **Real credentials (v0.6.1):** the valid cases of login, refresh, logout and key lookup get an account, a session or a key that exists, and must succeed. Generated ones never do.
  - **Excluded check:** `positive_data_acceptance`. It expects schema-valid input to be accepted, but a business refusal (`insufficient_funds`, `daily_limit_exceeded`) is a correct 422 on valid input. Every other default check is on.
  - **No longer skipped (v1.0):** `negative_data_rejection` for query parameters the schema does not declare. The API now refuses them with 422.
- **Browser tests (v0.5):** Playwright drives the real app on a local port with the same PostgreSQL harness. The harm is checked in the database: after a double click, an old form sent again, Esc during the payment, an outage, a proxy error or an answer that never arrived, there is exactly one transfer. Mutants (no `no-store`, error fragments not shown, a new key per send) make them fail.
- **Accessibility (v0.5):** axe-core runs the WCAG 2.0 to 2.2 A and AA rules on every screen, errors and dialogs included. It finds only part of the problems, so focus, keyboard and error text have their own tests.
- **Visual snapshots (v0.5):** only on Chromium from the pinned Playwright image, because fonts and rendering change with the system. Dates and ids are replaced with fixed text before the picture; up to 0.1% of the pixels may differ. A missing baseline fails instead of being created.
- **Load (v0.6):** Locust against the Compose stack: 24 customers reading, depositing, transferring and converting at a human pace, and 4 logins per second. The limits of the product stay on. It passes only if no request failed, every route was called enough times and each p95 is within its limit.
  - **The limits are measured, not chosen:** the highest p95 of five runs on the hosted runner, times 2, rounded up to the next 10 ms (`performance/limits.py`). They change only with five new measurements.
  - **It can fail:** with the password hashing back on the event loop, the job is red (one run, on the type of machine that gave four of the five measurements; GitHub also hands out a faster type). Stopping the API, changing one balance by hand or using a database that is not empty turn it red too.
  - **The money check** reads PostgreSQL, not the API: every balance equals its ledger, people and house together equal the deposits of each currency, each transfer has exactly one debit and one credit of its amount, each conversion has the four entries of its quote, and the operations stored are the ones confirmed with a 201.

- **Dynamic security scan (v1.1):** the Newman smoke runs through the proxy of OWASP ZAP, and ZAP attacks what it saw: query, body and path of all 14 operations, each attack with a new `Idempotency-Key`. Given only the OpenAPI document, ZAP stopped at the validation: 2 requests to transfers, both refused, and a green result.
  - **What turns it red:** an alert of Low risk or above that is not in `security/accepted.py` with a reason (the list is empty), an accepted alert that is gone, a 5xx the operation does not declare, an operation without a success or attacked less than its minimum, a scan that did not finish. Then the money check reads the ledger.
  - **Differences from the shipped stack:** only the rate limits, raised in `security/compose.yml`: they have their own tests and would absorb the attacks.
  - **Four rules are off**, each with its reason in `security/scan.py`: cloud metadata, user agents, Log4Shell, and DOM scripting, which opens browsers and took 297 of 330 seconds. A rule that ZAP skips by itself turns the job red.
  - **It can fail:** headers removed, SQL built from text, a quote that answers 500, an operation missing from the smoke, one cent changed by hand and ZAP not starting were each seen red.

## 5. Environments and data

- Each test session starts one `postgres:17-alpine` container, creates the restricted role, runs the Alembic migrations and cleans every table after each DB test — no test depends on another test's data.
- Data is created through the public API (`services/wallet/tests/factories.py`), never with fixed records.
- `docker compose up` runs the same stack for manual checks; CI builds both images and smoke-tests them together.

## 6. Entry and exit criteria (every release)

**Entry:** design for the release approved; plan written; previous release tagged.

**Exit:** ruff, ruff format, mypy strict and the docs lint green · full suite green with branch coverage ≥ 90% in each service · no `wip` mark · CI green on `main` (quality, both suites with the Pact contract, UI on 3 browsers, visual, Docker smoke, load with the p95 gate and the money check, ZAP scan, Allure publish) · README numbers equal to the canonical count · every bug found has an Issue with its root cause and regression test · tag `vX.Y.0` with release notes.

## 7. Known limits (by design)

- ZAP finds technical flaws, not business ones: BOLA, races and idempotency stay with pytest. No alert means that its rules found nothing, not that the API is secure.
- A refresh token and a quote work once, and an email signs up once. Most attacks on refresh, logout, conversions and signup end at "already used" or "already taken".
- The scan covers the API, not the pages. Their origin check, CSP, cache and session have their own tests.

- The rates are demonstration values and change only by hand.
- The house can owe any amount of a currency: there is no limit on its position.
- Used and expired quotes are not purged.
- The equivalent in reais of a transfer is fixed when it is sent; a later rate does not change the total of that day.
- Going back below migration 0005 is refused once money exists in another currency.

- The pages need JavaScript.
- A copied session cookie is not detected: the pages do not rotate the token, because two tabs would then log each other out. The defenses are HttpOnly, the 7-day life and logout.
- A change that recolors less than 0.1% of a picture (the logo alone, on a large screen) passes the visual tests on that size.

- **The antifraud rules are a filter, not a guarantee.** The facts are read outside the lock, so two simultaneous first transfers to a person both count as "first", and a small first transfer clears the way for a larger second one. Balance and daily limit are decided under the lock and always hold.
- During an antifraud outage every new transfer answers 503, even one that would be refused for lack of funds: the assessment comes before the balance check.
- The two services do not authenticate each other: antifraud is reachable only inside the compose network.
- A request cancelled mid-flight (`asyncio.CancelledError`) does not release its key; the fenced 30 s lease frees it, and the next retry runs again on fresh data. Releasing during cancellation is not reliable, so it is not attempted.
- If storing a refusal fails, the client still gets the real refusal; the key stays `processing` until its lease expires, then a retry decides again.

- A deadlock that still escaped would answer 409 `concurrent_update`; forcing one is not tested (ordered locks make it unreachable in the tested paths).
- Login attempts are counted before the password is checked, so more than 5 logins of one account in flight at once can answer 429 even with the right password.
- Anyone who knows an email can keep its login at 429 by failing on purpose: that limit counts per email, not per IP address.
- `POST /v1/auth/signup` answers 409 `email_taken` for a registered email. A limit of 30 signups per IP address per hour (a whole /64 on IPv6) stops long lists, not a single question or someone with many addresses. People behind one shared address share the limit. Closing it fully needs an email-confirmation flow.
- Behind a proxy, every client has the address of the proxy until uvicorn is told to trust it (`FORWARDED_ALLOW_IPS`): without that, all of them share one signup limit.
- Expired `rate_limits` rows are reused by the same bucket but never purged.
- The load gate does not show the maximum capacity, and it covers the API, not the pages. A slowdown that stays inside the margin (up to about twice the usual p95) passes.
- A burst of logins waits in line for two hashing threads: the others stay fast, the logins themselves get slower.
