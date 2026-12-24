# 💸 pytest Wallet API Suite — Two FastAPI Services with a Test-First Python Suite

[![CI](https://img.shields.io/github/actions/workflow/status/Kal9941/pytest-wallet-api-suite/ci.yml?branch=main&label=CI&logo=github&style=for-the-badge)](https://github.com/Kal9941/pytest-wallet-api-suite/actions/workflows/ci.yml)
![pytest](https://img.shields.io/badge/pytest-9-0A9EDC?style=for-the-badge&logo=pytest&logoColor=white)
![Python](https://img.shields.io/badge/Python-3.13-3776AB?style=for-the-badge&logo=python&logoColor=white)
![Testcontainers](https://img.shields.io/badge/Testcontainers-PostgreSQL%2017-2496ED?style=for-the-badge&logo=docker&logoColor=white)
[![AI Governance](https://img.shields.io/badge/AI%20Governance-ACF-blueviolet?style=for-the-badge)](#-ai-agent-governance-agents)

> **438 tests · 875 executions** · a wallet with web pages and an API, and the antifraud service it depends on (FastAPI, HTMX, PostgreSQL 17), both built and tested in this repo · release **v1.0.1**, the end of a basic → advanced plan: people hold reais, dollars and euros and convert between them without losing a cent, database tests run on a real PostgreSQL through Testcontainers, a Pact contract is verified on both sides in CI, the pages run on Chromium, Firefox and WebKit, a transfer that cannot be checked is refused, never approved blindly, and one minute of load with a p95 limit runs on every pull request. <!-- R-COUNT -->

[![Allure Report](https://img.shields.io/badge/Allure%20report-view%20live%20%E2%86%92-FF6A00?style=for-the-badge)](https://kal9941.github.io/pytest-wallet-api-suite/)

![Home page of the wallet: balance, deposit form and activity](services/wallet/tests/ui/baselines/home-desktop.png)

---

## ⚡ Executive Summary

| Capability | Implementation | Result |
| :--- | :--- | :--- |
| **Three currencies, no cent lost** | one integer division per conversion, rounded down, with the remainder stored; a quote holds its price for 60 seconds and works once; the house is the other side of every conversion | Hypothesis proves that the result is never above the exact value nor a full cent below it, and that a round trip never gains; rounding up, rounding twice or using a later rate fails the suite |
| **Two services that fail closed** | the wallet's consumer test writes a Pact file that the antifraud job replays; 2 s deadline over the whole call, and an outage frees the `Idempotency-Key` instead of storing an answer | 4 interactions verified in every run; with antifraud stopped: 503 in about 2 s and no money moved; back up, the same key completes the transfer once |
| **Money cannot be created, lost or sent twice** | row locks in id order, append-only ledger, `balance_cents >= 0` CHECK, mandatory `Idempotency-Key` stored with the money; Hypothesis state machine over the real API | after every random step, in each currency, `balance == SUM(ledger)` and `people + house == deposits`; 20 parallel retries → 1 debit; 50 crossed transfers → 0 deadlocks; 20 parallel overdrafts → exactly 10 succeed |
| **Fast under load, with a gate** | Locust sends one minute of customers and logins to the shipped images on every pull request; a p95 limit per route, then every balance is read from PostgreSQL | found that a login stopped every other request ([#26](https://github.com/Kal9941/pytest-wallet-api-suite/issues/26)): p95 of the balance 170 → 26–37 ms and of a transfer 510 → 100–190 ms on the same type of CI machine; with the old code the gate is red |
| **Money is safe behind the page too** | for transfers and conversions, Playwright double-clicks, resends the old form, presses Esc mid-payment, loses the answer, swaps it for a proxy error and stops antifraud; the review keeps one key until the outcome is known | the money moves once in every case, on 3 browsers; a lost answer is never shown as "not sent", and an expired price is never used |
| **Accessible and stable screens** | axe-core with the WCAG 2.2 AA rules; screenshots compared on a pinned browser image | 17 screens and states × 2 sizes without violations; 22 baselines, limit of 0.1% different pixels |
| **Real database and strict gates** | Testcontainers starts `postgres:17-alpine` and migrates it with Alembic; ruff, mypy `--strict`, branch coverage gate of 90% per service | 0 database mocks; branch coverage: wallet 98.68%, antifraud 100% |
| **Access control, limits and error contract** | Schemathesis over the OpenAPI schema and links; receipts filtered by owner in SQL (BOLA); rotating refresh tokens with reuse detection; rate limits counted in PostgreSQL | a stranger gets the same bytes as for a missing receipt; 20 parallel password guesses → exactly 5 checked; 14 of 14 wallet operations fuzzed in every run |

---

## 🔍 Code Tour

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
docs/              # test strategy, design documents and plans
```

Each service has its own dependencies, Docker image, tests and README: **[wallet-service](services/wallet/README.md)** · **[antifraud-service](services/antifraud/README.md)**. They never import each other (tested) and only talk over HTTP.

### Between the services

* **[clients/antifraud.py](services/wallet/src/wallet/clients/antifraud.py):** the fail-closed client: one deadline for the whole call, and anything but a valid decision means "unavailable".
* **[tests/integration/test_antifraud_client.py](services/wallet/tests/integration/test_antifraud_client.py):** the client against a real local server that is silent, drips bytes, redirects or answers garbage.
* **[tests/api/test_antifraud.py](services/wallet/tests/api/test_antifraud.py):** denial, outage and recovery seen by the API client; no lock or transaction is held while waiting.
* **[tests/contract/test_antifraud_pact.py](services/wallet/tests/contract/test_antifraud_pact.py)** and **[tests/test_pact_provider.py](services/antifraud/tests/test_pact_provider.py):** the two sides of the Pact contract.
* **[rules.py](services/antifraud/src/antifraud/rules.py):** the two risk rules, tested one unit on each side of every boundary.

### Under load

* **[performance/locustfile.py](performance/locustfile.py):** 24 customers who pay and convert at a human pace, and 4 logins per second, with every limit of the product on.
* **[performance/gate.py](performance/gate.py)** and **[limits.py](performance/limits.py):** the reasons to fail, as a tested function, and the five measurements behind each limit.
* **[performance/money.py](performance/money.py):** after the load, every cent and every operation the API confirmed must be in the database.
* **[tests/api/test_login_load.py](services/wallet/tests/api/test_login_load.py):** a password check held open must not stop another request, nor hold a database connection.

### In the browser

* **[tests/ui/test_resilience.py](services/wallet/tests/ui/test_resilience.py):** double click, Back, outage, lost answer and proxy errors; the database must hold exactly one transfer.
* **[tests/ui/server.py](services/wallet/tests/ui/server.py):** the real app on a free port, in a thread of the test process.
* **[tests/ui/screens.py](services/wallet/tests/ui/screens.py):** how to reach each screen and state, shared by the axe-core and the visual tests.
* **[tests/ui/visual.py](services/wallet/tests/ui/visual.py):** the screenshot comparison; it never writes a baseline unasked.
* **[src/wallet/web/transfers.py](services/wallet/src/wallet/web/transfers.py):** review and send: which outcomes keep the idempotency key and which discard it.
* **[tests/web/test_security.py](services/wallet/tests/web/test_security.py):** origin check, content security policy and cache headers on every page route.

### Between the currencies

* **[src/wallet/core/fx.py](services/wallet/src/wallet/core/fx.py):** the whole rounding policy, in pure functions over integers.
* **[tests/unit/test_fx.py](services/wallet/tests/unit/test_fx.py):** its properties, proven with Hypothesis.
* **[src/wallet/services/fx.py](services/wallet/src/wallet/services/fx.py):** quotes and conversions: four ledger entries, or none.
* **[tests/api/test_fx.py](services/wallet/tests/api/test_fx.py):** the price shown is the price paid; one quote, one conversion, even with 20 parallel requests.
* **[tests/ui/test_convert.py](services/wallet/tests/ui/test_convert.py):** convert and pay in dollars in a browser, with expired prices and lost answers.

### Inside the wallet

* **[tests/conftest.py](services/wallet/tests/conftest.py):** the Testcontainers harness — one Postgres per session, the restricted role, Alembic to head, cleanup after each DB test.
* **[tests/factories.py](services/wallet/tests/factories.py):** data builders that go through the public API (`user`, `deposit`, `transfer`), so tests never depend on fixed records.
* **[tests/integration/test_ledger_invariant.py](services/wallet/tests/integration/test_ledger_invariant.py):** conservation of money checked straight from the database after mixed deposits and transfers.
* **[tests/property/test_money_machine.py](services/wallet/tests/property/test_money_machine.py):** the Hypothesis state machine that drives the async API from a sync runner and checks the conservation of each currency after every random step.
* **[tests/api/test_concurrency.py](services/wallet/tests/api/test_concurrency.py):** real parallel requests (`asyncio.gather`) asserting invariants and counts, never which request won.
* **[tests/api/test_authorization.py](services/wallet/tests/api/test_authorization.py):** BOLA tests: who can open which receipt, and what a stranger sees.
* **[tests/fuzz/test_stateful.py](services/wallet/tests/fuzz/test_stateful.py):** Schemathesis workflows that follow the OpenAPI links from a transfer to its receipt.
* **[postman/wallet-smoke.postman_collection.json](postman/wallet-smoke.postman_collection.json):** black-box smoke of the Docker image, run by Newman.
* **[src/wallet/api/idempotency.py](services/wallet/src/wallet/api/idempotency.py):** the exactly-once wrapper: reserve the key, run the money operation, store the answer in the same transaction.
* **[tests/api/test_refresh.py](services/wallet/tests/api/test_refresh.py):** refresh rotation, reuse detection and family revocation.
* **[tests/api/test_statement.py](services/wallet/tests/api/test_statement.py):** cursor pagination that stays correct while new entries arrive.
* **[src/wallet/services/transfers.py](services/wallet/src/wallet/services/transfers.py):** ordered row locks, then balance and São Paulo daily-limit checks under the lock, then the double ledger write.
* **[src/wallet/api/errors.py](services/wallet/src/wallet/api/errors.py):** RFC 9457 problem details for every error.
* **[migrations/versions/0001_initial_schema.py](services/wallet/migrations/versions/0001_initial_schema.py):** schema, CHECK constraints and the least-privilege grants.

---

## 🏗️ Architecture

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

---

## 🧪 Test Distribution

| Service | Layer | Files | Tests |
| :--- | :--- | :--- | ---: |
| Wallet | Unit | config, money, keys, cursor, security, clock, retryable errors, rate-limit windows, service isolation (32) · rounding and rates (7) · typed money and dates of the pages (10) | 49 <!-- R-COUNT: services/wallet/tests/unit --> |
| Wallet | Integration | schema and grants, ledger invariant, idempotency, migrations, rate-limit counter (21) · three currencies and the upgrade (7) · antifraud client (11) | 39 <!-- R-COUNT: integration --> |
| Wallet | API: accounts | signup (8), login (3), logins at once (2), refresh (7), me (6), authorization (6), rate limits (15) | 47 |
| Wallet | API: money | deposits (6), keys (6), transfers (12), statement (13), receipt (3), daily limit (8), antifraud (13) | 61 |
| Wallet | API: currencies | quotes and conversions (16), currency in every route (10) | 26 |
| Wallet | API: retries and races | idempotent deposits (12) and transfers (7), concurrency (8) | 27 |
| Wallet | API: contract with clients | errors (6), health (2), OpenAPI (18), unknown query parameters (5) | 31 |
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
| Performance | Unit | the p95 gate (6), the money check (10) | 16 <!-- R-COUNT: performance/tests --> |
| **Total** | | wallet 413 · antifraud 9 · performance 16 | **438** <!-- R-COUNT --> |

The 438 test functions run as 875 executions: parametrized boundaries and input classes, and the UI journeys once per browser. The state machine and each fuzz test count once, although they generate hundreds of requests. The load itself is not a test function and is not counted. <!-- R-COUNT -->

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
| **Accessibility** | Can everyone use every screen? | axe-core with the WCAG 2.2 AA rules; no rule turned off |
| **Visual** | Did the look change without anyone asking? | full-page pictures compared with approved baselines |
| **Smoke** | Do the shipped images work together? | Newman calls the running stack from outside: 22 requests, 36 assertions |
| **Load** | Does it stay fast, and the money right, with many people at once? | Locust for one minute against the running stack; a p95 limit per route and a check of every balance |

In the wallet's other tests antifraud is a fake that answers with the same objects the Pact contract contains. The ranked risks behind all this are in [docs/test-strategy.md](docs/test-strategy.md).

---

## ⚙️ Getting Started

Requirements: [uv](https://docs.astral.sh/uv/) and Docker running.

```bash
docker compose up --build     # pages and API on http://localhost:8000 (OpenAPI at /docs)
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
    W -->|Pact file| A[Antifraud suite +<br/>Pact provider]
    W -->|results| R[Allure report<br/>on GitHub Pages]
    Q -->|results| R
    A -->|results, main only| R
    U -->|results| R
    V -->|results| R
```

| Job | What turns it red |
| :--- | :--- |
| Lint, format, types, docs | a ruff finding, an unformatted file, a type error, a broken agent-docs structure, a failing test of the performance gate |
| Wallet suite + Pact consumer | a failing test, branch coverage below 90%, a missing Pact file |
| Antifraud suite + Pact provider | a failing test, branch coverage below 90%, an answer that breaks what the wallet expects |
| UI journeys (one job per browser) | a failing journey, an accessibility violation; a failure carries the trace and the screenshot |
| Visual snapshots | a screen that differs from its approved baseline |
| Docker images + Newman smoke | an image that does not build or become healthy, a failed smoke assertion, a page or style missing from the image, a service found inside the other's image |
| Load, p95 gate + money check | a route above its p95 limit, any failed request, too few requests to judge, a balance or an operation that does not add up |
| Allure report (on `main`) | publishes the results of every suite, with history, to [GitHub Pages](https://kal9941.github.io/pytest-wallet-api-suite/) |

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
| **v1.0** ✅ | Multi-currency: reais, dollars and euros, quoted conversions, rounding proven by property-based tests |

---

## 👤 Author

**Klismam Monteiro** — QA Automation Engineer
* **LinkedIn:** [klismam-monteiro](https://www.linkedin.com/in/klismam-monteiro-17bb37201)
* **GitHub:** [@Kal9941](https://github.com/Kal9941)
* **Email:** [klismammonteiro1994@gmail.com](mailto:klismammonteiro1994@gmail.com)

**License:** distributed under the MIT License — see [LICENSE](LICENSE).
