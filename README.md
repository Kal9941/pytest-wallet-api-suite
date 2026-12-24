# 💸 pytest Wallet API Suite — A Multi-Currency Wallet Tested in Python, from Unit to Load

[![CI](https://img.shields.io/github/actions/workflow/status/Kal9941/pytest-wallet-api-suite/ci.yml?branch=main&label=CI&logo=github&style=for-the-badge)](https://github.com/Kal9941/pytest-wallet-api-suite/actions/workflows/ci.yml)
![pytest](https://img.shields.io/badge/pytest-9-0A9EDC?style=for-the-badge&logo=pytest&logoColor=white)
![Python](https://img.shields.io/badge/Python-3.13-3776AB?style=for-the-badge&logo=python&logoColor=white)
![Testcontainers](https://img.shields.io/badge/Testcontainers-PostgreSQL%2017-2496ED?style=for-the-badge&logo=docker&logoColor=white)
![Playwright](https://img.shields.io/badge/Playwright-3%20browsers-2EAD33?style=for-the-badge&logo=playwright&logoColor=white)
[![AI Governance](https://img.shields.io/badge/AI%20Governance-ACF-blueviolet?style=for-the-badge)](#-ai-agent-governance-agents)

> **462 tests · 921 executions** · REST API, web pages on Chromium, Firefox and WebKit, PostgreSQL 17 · a digital wallet made of two Python services, built and tested in this repository. The tests check that money is never lost, never sent twice, and never sent when the fraud check cannot answer. <!-- R-COUNT -->

[![Allure Report](https://img.shields.io/badge/Allure%20report-view%20live%20%E2%86%92-FF6A00?style=for-the-badge)](https://kal9941.github.io/pytest-wallet-api-suite/)

| Balance in three currencies | A conversion at a held price |
| :---: | :---: |
| ![Home page: currency switch, balance, deposit form and activity](services/wallet/tests/ui/baselines/home-desktop.png) | ![Conversion dialog: the amount to receive, the price and how long it is held](services/wallet/tests/ui/baselines/price-desktop.png) |

These screenshots are the approved pictures that the visual tests compare against. This is a demonstration product: the money and the exchange rates are not real. Amounts follow the Brazilian format, so `R$ 1.204,10` is 1,204.10 reais.

**Short on time?** Open the [live test report](https://kal9941.github.io/pytest-wallet-api-suite/), read the [bugs found](#bugs-found-and-fixed), or [see it refuse a payment](#see-it-fail-safely) on your machine.

---

## ⚡ Executive Summary

| Capability | Implementation | Result |
| :--- | :--- | :--- |
| **Money is never lost or sent twice** | row locks, an append-only ledger and a mandatory `Idempotency-Key`; Hypothesis plays random sequences against the real API | 20 parallel retries → 1 debit; 20 parallel payments with money for 10 → exactly 10 succeed; 50 crossed transfers → 0 deadlocks |
| **Conversions exact to the cent** | reais, dollars and euros; integer arithmetic, one rounding per conversion, a price held for 60 seconds and used once | property-based tests check, over generated amounts and rates, that a round trip never gains and that less than one cent is rounded off |
| **A failing service cannot approve a payment** | the wallet asks an antifraud service before every transfer; a contract test (Pact) checks both services in CI | with antifraud stopped: 503 in about 2 s and no money moved; when it is back, the same key pays once |
| **Speed checked on every pull request** | one minute of Locust load on the Docker images, a p95 limit for each of 7 main operations, then a check of every balance in PostgreSQL | fixing a [login that blocked all other requests](https://github.com/Kal9941/pytest-wallet-api-suite/issues/26) cut the p95 of a transfer from 510 ms to 100–190 ms on the same type of CI machine |
| **Safe with impatient users** | Playwright double-clicks, goes back, resends old forms and drops the server's answer, on 3 browsers | the money moves once in every case, checked in the database |
| **Accessible and stable screens** | axe-core with the WCAG 2.2 AA rules; screenshots compared on a pinned browser image | axe-core finds no violation on 17 screens and states × 2 sizes; 22 visual baselines |
| **API security** | OWASP ZAP attacks requests that really work, on every pull request; Schemathesis fuzzing; attempts to open other people's receipts (BOLA); rate limits | 14 of 14 wallet operations attacked and fuzzed; a planted SQL injection turns the job red; 20 parallel password guesses → exactly 5 checked |
| **Real database, strict gates** | Testcontainers with PostgreSQL 17 and Alembic; ruff, mypy `--strict`, 90% branch coverage required per service | no database mocks; branch coverage: wallet 98.69%, antifraud 100% |

### Bugs found and fixed

Each one has a report with steps, evidence, root cause and the regression test that now guards it.

| Bug | Severity | Root cause |
| :--- | :--- | :--- |
| [A login blocks every other request](https://github.com/Kal9941/pytest-wallet-api-suite/issues/26) | high | password hashing on the only event loop of the process |
| [A failed "Load older" breaks the activity table](https://github.com/Kal9941/pytest-wallet-api-suite/issues/30) | medium | an error page was placed inside the table, and a lost answer was ignored |
| [Signup accepts a name above the declared limit](https://github.com/Kal9941/pytest-wallet-api-suite/issues/27) | low | spaces were removed before the length was checked |
| [A malformed form answers 500 instead of 400](https://github.com/Kal9941/pytest-wallet-api-suite/issues/29) | low | the framework's own 400 was treated as a crash |

---

## 🔍 Code Tour

### Start with these six files

| File | What it shows |
| :--- | :--- |
| [test_money_machine.py](services/wallet/tests/property/test_money_machine.py) | property-based testing: random deposits, transfers, conversions and retries, with every balance checked after each step |
| [test_concurrency.py](services/wallet/tests/api/test_concurrency.py) | race conditions tested with real parallel requests, without `sleep` |
| [test_resilience.py](services/wallet/tests/ui/test_resilience.py) | Playwright: double click, Back, outage and lost answers, with the result read from the database |
| [test_antifraud_pact.py](services/wallet/tests/contract/test_antifraud_pact.py) | consumer-driven contract testing with Pact |
| [conftest.py](services/wallet/tests/conftest.py) | fixtures: a real PostgreSQL per session, migrations, cleanup after each test |
| [locustfile.py](performance/locustfile.py) | load model: customers at a human pace while others log in |

### Repository map

```text
services/
├── wallet/        # accounts, money, transfers, conversions · owns the database · Pact consumer
│   ├── src/wallet/     api → services → repositories · clients (antifraud) · core · db · schemas
│   │                   web (pages: templates, static)
│   ├── migrations/     Alembic
│   └── tests/          unit · integration · api · web · contract · property · fuzz · ui
└── antifraud/     # stateless risk rules · no database · Pact provider
    ├── src/antifraud/  main (routes) · rules · schemas
    └── tests/          rules · api · contract
postman/           # Newman smoke of the running stack
performance/       # Locust load, p95 gate and money check of the running stack
security/          # OWASP ZAP scan of the running stack and its gate
docs/              # test strategy, design documents and plans
```

Each service has its own dependencies, Docker image, tests and README: **[wallet-service](services/wallet/README.md)** · **[antifraud-service](services/antifraud/README.md)**. They never import each other (tested) and only talk over HTTP.

<details>
<summary><b>More files, by topic</b></summary>

**Between the services**

* **[clients/antifraud.py](services/wallet/src/wallet/clients/antifraud.py):** the fail-closed client: one deadline for the whole call, and anything but a valid decision means "unavailable".
* **[tests/integration/test_antifraud_client.py](services/wallet/tests/integration/test_antifraud_client.py):** the client against a real local server that is silent, drips bytes, redirects or answers garbage.
* **[tests/api/test_antifraud.py](services/wallet/tests/api/test_antifraud.py):** denial, outage and recovery seen by the API client; no lock or transaction is held while waiting.
* **[tests/test_pact_provider.py](services/antifraud/tests/test_pact_provider.py):** the provider side of the Pact contract.
* **[rules.py](services/antifraud/src/antifraud/rules.py):** the two risk rules, tested one unit on each side of every boundary.

**Under load**

* **[performance/gate.py](performance/gate.py)** and **[limits.py](performance/limits.py):** the reasons to fail, as a tested function, and the five measurements behind each limit.
* **[performance/money.py](performance/money.py):** after the load, every cent and every operation the API confirmed must be in the database.
* **[tests/api/test_login_load.py](services/wallet/tests/api/test_login_load.py):** a password check held open must not stop another request, nor hold a database connection.

**Under attack**

* **[security/scan.py](security/scan.py):** ZAP learns valid requests from the Newman smoke, then attacks the query, the body and the path of each one.
* **[security/gate.py](security/gate.py):** the reasons to fail, as a tested function: a scan that did not reach an operation never passes.
* **[tests/api/test_unknown_fields.py](services/wallet/tests/api/test_unknown_fields.py):** a misspelled `curency` is refused; before v1.1 it moved the money in reais.

**In the browser**

* **[tests/ui/server.py](services/wallet/tests/ui/server.py):** the real app on a free port, in a thread of the test process.
* **[tests/ui/screens.py](services/wallet/tests/ui/screens.py):** how to reach each screen and state, shared by the axe-core and the visual tests.
* **[tests/ui/visual.py](services/wallet/tests/ui/visual.py):** the screenshot comparison; it never writes a baseline unasked.
* **[src/wallet/web/transfers.py](services/wallet/src/wallet/web/transfers.py):** review and send: which outcomes keep the idempotency key and which discard it.
* **[tests/web/test_security.py](services/wallet/tests/web/test_security.py):** origin check on every form route; content security policy and cache headers on the pages.

**Between the currencies**

* **[src/wallet/core/fx.py](services/wallet/src/wallet/core/fx.py):** the whole rounding policy, in pure functions over integers.
* **[tests/unit/test_fx.py](services/wallet/tests/unit/test_fx.py):** its properties, checked with Hypothesis.
* **[src/wallet/services/fx.py](services/wallet/src/wallet/services/fx.py):** quotes and conversions: four ledger entries, or none.
* **[tests/api/test_fx.py](services/wallet/tests/api/test_fx.py):** the price shown is the price paid; one quote, one conversion, even with 20 parallel requests.
* **[tests/ui/test_convert.py](services/wallet/tests/ui/test_convert.py):** convert and pay in dollars in a browser, with expired prices and lost answers.

**Inside the wallet**

* **[tests/factories.py](services/wallet/tests/factories.py):** data builders that go through the public API (`user`, `deposit`, `transfer`), so tests never depend on fixed records.
* **[tests/integration/test_ledger_invariant.py](services/wallet/tests/integration/test_ledger_invariant.py):** conservation of money checked straight from the database after mixed deposits and transfers.
* **[tests/api/test_authorization.py](services/wallet/tests/api/test_authorization.py):** BOLA tests: who can open which receipt, and what a stranger sees.
* **[tests/fuzz/test_stateful.py](services/wallet/tests/fuzz/test_stateful.py):** Schemathesis workflows that follow the OpenAPI links: deposit → statement, transfer → receipt, quote → conversion.
* **[postman/wallet-smoke.postman_collection.json](postman/wallet-smoke.postman_collection.json):** black-box smoke of the Docker image, run by Newman.
* **[src/wallet/api/idempotency.py](services/wallet/src/wallet/api/idempotency.py):** the exactly-once wrapper: reserve the key, run the money operation, store the answer in the same transaction.
* **[tests/api/test_refresh.py](services/wallet/tests/api/test_refresh.py):** refresh rotation, reuse detection and family revocation.
* **[tests/api/test_statement.py](services/wallet/tests/api/test_statement.py):** cursor pagination that stays correct while new entries arrive.
* **[src/wallet/services/transfers.py](services/wallet/src/wallet/services/transfers.py):** ordered row locks, then balance and São Paulo daily-limit checks under the lock, then the double ledger write.
* **[src/wallet/api/errors.py](services/wallet/src/wallet/api/errors.py):** RFC 9457 problem details for every error.
* **[migrations/versions/0001_initial_schema.py](services/wallet/migrations/versions/0001_initial_schema.py):** schema, CHECK constraints and the least-privilege grants.

</details>

---

## 🏗️ Architecture

People pay each other with a key, an email or a short alias, as in Pix, Brazil's instant payment system.

```mermaid
flowchart LR
    C([Client]) -->|HTTP + JWT| W
    B([Browser]) -->|HTML + session cookie| W
    subgraph compose["Docker Compose network"]
        W["<b>wallet-service</b><br/>FastAPI :8000<br/>accounts, money, transfers,<br/>conversions, web pages"]
        A["<b>antifraud-service</b><br/>FastAPI, internal only<br/>stateless rules"]
        DB[("PostgreSQL 17<br/>wallets, ledger, keys")]
        W -->|"POST /v1/assessments<br/>2 s deadline"| A
        W -->|"restricted role"| DB
    end
    W -.->|consumer test writes| P[/Pact file/]
    P -.->|replayed against| A
```

What happens to a transfer:

```mermaid
sequenceDiagram
    participant C as Client
    participant W as wallet-service
    participant A as antifraud-service
    participant DB as PostgreSQL
    C->>W: POST /v1/transfers + Idempotency-Key
    W->>DB: reserve the key, read the facts
    Note over W,DB: no transaction or lock is open while asking
    W->>A: amount in reais, account age, first transfer to this recipient?
    alt approved
        A-->>W: approved
        W->>DB: lock the wallets, check balance and daily limit, write
        W-->>C: 201 completed
    else denied
        A-->>W: denied + reasons
        W-->>C: 422 transfer_denied (stored: a retry gets the same answer)
    else no valid answer in 2 s
        W->>DB: release the key
        W-->>C: 503 antifraud_unavailable (retry with the same key)
    end
```

The wallet sends antifraud three facts and nothing that identifies a person. The client is not told which rule denied a transfer; the wallet logs it.

What the project does not cover, and why, is written down in [Known limits](docs/test-strategy.md#7-known-limits-by-design).

---

## 🧪 Test Distribution

### What each layer proves

| Layer | The question it answers | How |
| :--- | :--- | :--- |
| **Unit** | Is each rule right at its limits? | pure functions, one value on each side of a boundary |
| **Integration** | Do the database and the network client behave as the code assumes? | real PostgreSQL; a real local server that misbehaves on purpose |
| **API** | Does a client get the right answer, and does the money agree with it? | HTTP requests against the app and the database, including parallel ones |
| **Web** | Does each page route keep the session, the money and the typed values right? | the same HTTP client, reading the HTML fragments |
| **Contract** | Can either service change without breaking the other? | the wallet writes down what it needs (Pact); antifraud must prove it still delivers it |
| **Property** | Does money stay correct in sequences nobody thought of? | Hypothesis plays random deposits, transfers, quotes, conversions, rate changes, retries and clock jumps |
| **Fuzz** | Does the API keep its own OpenAPI promises for unexpected input? | Schemathesis generates valid and invalid requests for every operation |
| **UI journeys** | Can a person do it in a real browser, even impatient or offline? | Playwright on Chromium, Firefox and WebKit against the real app and database |
| **Accessibility** | Does any screen break the accessibility rules that a tool can check? | axe-core with the WCAG 2.2 AA rules; no rule turned off |
| **Visual** | Did a screen change by accident? | full-page pictures compared with approved baselines |
| **Smoke** | Do the shipped images work together? | Newman calls the running stack from outside: 31 requests, 54 assertions |
| **Security scan** | What does an attacker get from requests that work? | OWASP ZAP attacks all 14 operations of the running stack; then every balance is checked |
| **Load** | Does it stay fast, and the money right, with many people at once? | Locust for one minute against the running stack; a p95 limit for each operation in the load and a check of every balance |

In the wallet's other tests antifraud is a fake that answers with the same objects the Pact contract contains. The ranked risks behind all this are in [docs/test-strategy.md](docs/test-strategy.md).

### Tests by feature

The 462 test functions run as 921 executions: parametrized boundaries and input classes, and the UI journeys once per browser. The state machine and each fuzz test count once, although they generate hundreds of requests. The load and the security scan are not test functions and are not counted. <!-- R-COUNT -->

<details>
<summary><b>Count per service and feature</b></summary>

| Service | Layer | Files | Tests |
| :--- | :--- | :--- | ---: |
| Wallet | Unit | config, money, keys, cursor, security, clock, retryable errors, rate-limit windows, service isolation (32) · rounding and rates (7) · typed money and dates of the pages (10) | 49 <!-- R-COUNT: services/wallet/tests/unit --> |
| Wallet | Integration | schema and grants, ledger invariant, idempotency, migrations, rate-limit counter (21) · three currencies and the upgrade (7) · antifraud client (11) | 39 <!-- R-COUNT: integration --> |
| Wallet | API: accounts | signup (8), login (3), logins at once (2), refresh (7), me (6), authorization (6), rate limits (15) | 47 |
| Wallet | API: money | deposits (6), keys (6), transfers (12), statement (13), receipt (3), daily limit (8), antifraud (13) | 61 |
| Wallet | API: currencies | quotes and conversions (16), currency in every route (10) | 26 |
| Wallet | API: retries and races | idempotent deposits (12) and transfers (7), concurrency (8) | 27 |
| Wallet | API: contract with clients | errors (6), health (2), OpenAPI (18), unknown query parameters (5), unknown body fields (5), security headers (1) | 37 |
| Wallet | Web pages over HTTP | login (8), signup (6), session (5), security (10), home (4), deposit (12), load older (3), transfer (19), receipt (2), convert and currencies (23) | 92 <!-- R-COUNT: web --> |
| Wallet | Contract | Pact consumer | 1 <!-- R-COUNT: services/wallet/tests/contract --> |
| Wallet | Property | Hypothesis state machine | 1 <!-- R-COUNT: property --> |
| Wallet | Fuzz | Schemathesis, per operation and over OpenAPI links | 2 <!-- R-COUNT: fuzz --> |
| Wallet | UI: journeys | main journeys (5), convert (9), resilience (11), dialog by keyboard (1), phone and console (4) | 30 <!-- R-COUNT: UI journeys --> |
| Wallet | UI: accessibility | axe-core on every screen and state | 1 <!-- R-COUNT: accessibility --> |
| Wallet | UI: visual | baselines (1), the comparison itself (5) | 6 <!-- R-COUNT: visual --> |
| Antifraud | Unit | rules at their boundaries, service isolation | 2 |
| Antifraud | API | decisions, strict input, OpenAPI, health | 6 |
| Antifraud | Contract | Pact provider verification | 1 |
| Performance | Unit | the p95 gate (6), the money check (11) | 17 <!-- R-COUNT: performance/tests --> |
| Security | Unit | the gate of the ZAP scan | 17 <!-- R-COUNT: security/tests --> |
| **Total** | | wallet 419 · antifraud 9 · performance 17 · security 17 | **462** <!-- R-COUNT --> |

</details>

---

## ⚙️ Getting Started

Requirements: [uv](https://docs.astral.sh/uv/) and Docker running. Node.js only for the Newman smoke and the security scan.

```bash
git clone https://github.com/Kal9941/pytest-wallet-api-suite.git && cd pytest-wallet-api-suite
docker compose up -d --build --wait api     # pages and API on http://localhost:8000 (OpenAPI at /docs)
```

### See it fail safely

With the stack running, in a Bash terminal (Git Bash on Windows), create two people and give Ana R$ 500.00:

```bash
API=http://localhost:8000/v1; JSON="Content-Type: application/json"
for who in ana bruno; do
  curl -s $API/auth/signup -H "$JSON" -d "{\"name\":\"$who\",\"email\":\"$who@example.com\",\"password\":\"demo-password-1\"}"
done
TOKEN=$(curl -s $API/auth/login -H "$JSON" -d '{"email":"ana@example.com","password":"demo-password-1"}' | sed 's/.*"access_token":"\([^"]*\)".*/\1/')
AUTH="Authorization: Bearer $TOKEN"
curl -s $API/wallet/deposits -H "$AUTH" -H "$JSON" -H "Idempotency-Key: deposit-0001" -d '{"amount_cents":50000}'
pay() { curl -s -w ' [%{http_code}]\n' $API/transfers -H "$AUTH" -H "$JSON" -H "Idempotency-Key: $1" -d '{"to_key":"bruno@example.com","amount_cents":1250}'; }
```

Then pay twice with one key, and once while antifraud is down:

```bash
pay lunch-0001; pay lunch-0001          # 201 twice with the same id: one payment
docker compose stop antifraud
pay taxi-0001                           # 503 in about 2 seconds: nothing was sent
docker compose up -d --wait antifraud
pay taxi-0001                           # 201: the same key now pays, once
curl -s $API/wallet -H "$AUTH"          # 47500 cents: two payments of R$ 12.50
```

### Run the tests

```bash
uv sync --all-packages                            # Python 3.13 + both services
uv run --directory services/wallet pytest         # starts PostgreSQL, writes the Pact file
uv run --directory services/antifraud pytest      # verifies the Pact file
```

The wallet goes first: its consumer test writes the contract that the antifraud suite verifies. Without that file the antifraud suite fails instead of skipping.

One test: `uv run --directory services/wallet pytest tests/api/test_transfers.py::test_transfer_moves_money_between_wallets`.

Browser tests, in their own run:

```bash
uv run playwright install chromium firefox webkit
uv run --directory services/wallet pytest tests/ui -m "not visual" --browser chromium
uv run --directory services/wallet pytest tests/ui -m visual --browser chromium --browser-image
```

Smoke against the running stack: `npx newman@6 run postman/wallet-smoke.postman_collection.json -e postman/local.postman_environment.json`.

### Run the load

```bash
docker compose down -v && docker compose up -d --build --wait api   # the money check needs an empty database
uv run --directory performance locust                               # one minute; report in performance/results
uv run --directory performance python money.py
```

`down -v` deletes the data of the local stack. The limits were measured on GitHub's runner; on another machine they are only a reference.

### Run the security scan

```bash
docker compose -f docker-compose.yml -f security/compose.yml up -d --build --wait api
uv run --directory security python scan.py                          # about 2 minutes; report in security/results
uv run --directory performance python money.py --ledger-only
```

It attacks only the local stack, and it leaves test data there. The first run downloads the ZAP image (3.5 GB).

---

## 🔄 CI/CD

[`.github/workflows/ci.yml`](.github/workflows/ci.yml) runs on every push to `main` and on every pull request:

```mermaid
flowchart LR
    S([push or pull request]) --> Q[Lint, format,<br/>types, docs]
    S --> W[Wallet suite +<br/>Pact consumer]
    S --> U[UI journeys × 3 browsers<br/>+ axe-core]
    S --> V[Visual snapshots,<br/>pinned image]
    S --> D[Docker images +<br/>Newman smoke]
    S --> L[Load, p95 gate +<br/>money check]
    S --> Z[OWASP ZAP scan +<br/>money check]
    W -->|Pact file| A[Antifraud suite +<br/>Pact provider]
    W -->|results| R[Allure report on<br/>GitHub Pages, main only]
    Q -->|results| R
    A -->|results| R
    U -->|results| R
    V -->|results| R
```

| Job | What turns it red |
| :--- | :--- |
| Lint, format, types, docs | a ruff finding, an unformatted file, a type error, a broken agent-docs structure, a failing test of the performance or security gate |
| Wallet suite + Pact consumer | a failing test, branch coverage below 90%, a missing Pact file |
| Antifraud suite + Pact provider | a failing test, branch coverage below 90%, an answer that breaks what the wallet expects |
| UI journeys (one job per browser) | a failing journey, an accessibility violation; a failure carries the trace and the screenshot |
| Visual snapshots | a screen that differs from its approved baseline |
| Docker images + Newman smoke | an image that does not build or become healthy, a failed smoke assertion, a page or style missing from the image, a service found inside the other's image |
| Load, p95 gate + money check | a route above its p95 limit, any failed request, too few requests to judge, a balance or an operation that does not add up |
| ZAP scan + money check | an alert nobody accepted, an undeclared server error, an operation that was not attacked enough, a balance that does not add up |
| Commit messages (pull requests) | a commit message or pull request text that breaks the project's rules |
| Allure report (on `main`) | publishes the results of every pytest suite, with history, to [GitHub Pages](https://kal9941.github.io/pytest-wallet-api-suite/) |

---

## 🤖 AI Agent Governance (`.agents/`)

AI coding agents work on this repository under the [Agents Context Framework](https://github.com/Kal9941/agents-context-framework) (DEV profile, test-first on every change): rules, system facts, backlog and history live in four files, each split into a hot part read at every session start and a cold part opened on demand.

| File | Holds |
| :--- | :--- |
| [`AGENTS.md`](.agents/AGENTS.md) | operating rules with stable anchors (`[R-*]`): test-first, quality gates, contracts, the README standard |
| [`PROJECT_CONTEXT.md`](.agents/PROJECT_CONTEXT.md) | architecture, business rules, API contracts and the canonical test inventory |
| [`ROADMAP.md`](.agents/ROADMAP.md) | release backlog and session coordination |
| [`LOGS.md`](.agents/LOGS.md) | what was validated and delivered |

Session skills in `.agents/skills/`: `init-project-context`, `update-context`, `pre-commit`. `node .agents/lint-agents.js` checks the structure in CI.

---

## 🔮 Roadmap

| Release | Theme |
| :--- | :--- |
| **v0.1** ✅ | Foundation: auth, deposits, keys, transfers, statement, Testcontainers, gates, CI |
| **v0.2** ✅ | Safe money: `Idempotency-Key`, row locks, São Paulo daily limit, parallel transfers, Hypothesis stateful testing |
| **v0.3** ✅ | Robust API: Schemathesis fuzzing, authorization (BOLA) tests, rate limits, Newman smoke |
| **v0.4** ✅ | Microservices: antifraud service, Pact consumer and provider, fail closed on outage |
| **v0.5** ✅ | UI: Jinja2 + HTMX, Playwright for Python, axe-core, visual snapshots |
| **v0.6** ✅ | Performance: Locust with a p95 gate and a money check, logins off the event loop, final test strategy |
| **v1.0** ✅ | Multi-currency: reais, dollars and euros, quoted conversions, rounding checked by property-based tests |
| **v1.1** ✅ | Security: OWASP ZAP on every operation, unknown body fields refused, security headers |

---

## 👤 Author

**Klismam Monteiro** — QA Automation Engineer
* **LinkedIn:** [klismam-monteiro](https://www.linkedin.com/in/klismam-monteiro-17bb37201)
* **GitHub:** [@Kal9941](https://github.com/Kal9941)
* **Email:** [klismammonteiro1994@gmail.com](mailto:klismammonteiro1994@gmail.com)

**License:** distributed under the MIT License — see [LICENSE](LICENSE).
