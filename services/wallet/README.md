# wallet-service

Part of [pytest Wallet API Suite](../../README.md), where the architecture, the tests and the pipeline are explained.

## Purpose

Accounts, balances in three currencies, transfers and conversions. It owns the PostgreSQL database and asks [antifraud-service](../antifraud/README.md) before every transfer. In the Pact contract it is the **consumer**.

## Routes

| Area | Routes |
| :--- | :--- |
| Accounts | `POST /v1/auth/signup` · `/login` · `/refresh` · `/logout` · `GET /v1/me` |
| Wallet | `GET /v1/wallet` · `POST /v1/wallet/deposits` · `GET /v1/wallet/statement` |
| Currencies | `POST /v1/quotes` · `POST /v1/conversions` |
| Transfers | `GET /v1/keys/{key}` · `POST /v1/transfers` · `GET /v1/transfers/{transfer_id}` |
| Pages | `/` · `/login` · `/signup` · `/transfer` · `/convert` · `/receipts/{id}` |
| Operations | `GET /health` · OpenAPI at `/docs` |

Deposits, transfers and conversions require an `Idempotency-Key` header. Every `/v1` error is an RFC 9457 problem document with a stable `code`. A query parameter or a body field that a route does not declare answers 422.

The pages (Jinja2 + HTMX, in `src/wallet/web`) use an HttpOnly session cookie that `/v1` does not accept, and they need JavaScript.

## Currencies

Everyone has a wallet in `BRL`, `USD` and `EUR`. Deposits, transfers and the statement take an optional `currency`; without it they work in reais. The daily limit is one per person, in reais, over all currencies.

To convert, ask for a quote (`{"from_currency": "BRL", "to_currency": "USD", "amount_cents": 10000}`) and send its `id` to `/v1/conversions` within 60 seconds. The amount in the quote is exactly what arrives. The result is rounded down, and the remainder, less than one cent, stays with the house.

The rates are demonstration values. They live in `fx_rates`, in millionths of a real for one unit, and the app may only read them. The owner of the database adds a new one; the newest that is already valid counts, and quotes already given keep their price:

```bash
docker compose exec postgres psql -U wallet -d wallet -c \
  "INSERT INTO fx_rates (currency, brl_micros, valid_from) VALUES ('USD', 5483000, now())"
```

## Run

From the repository root: `docker compose up --build`, then http://localhost:8000.

**Upgrading a database from v0.6:** stop the API before the migration, and never run v0.6 on the migrated database. It knows one wallet per person: it could put a deposit in reais into the wallet of another currency.

To run the wallet outside Docker, with only PostgreSQL in a container, copy [`.env.example`](../../.env.example) to `.env` in the repository root and fill it in. The passwords of the Compose database are `wallet-app-dev` and `wallet-owner-dev`, and the pages need `SESSION_COOKIE_SECURE=false` on plain HTTP. Then, from the repository root:

```bash
docker compose run -d --name wallet-db --publish 5432:5432 postgres
uv run --env-file .env --directory services/wallet alembic upgrade head
uv run --package antifraud-service uvicorn antifraud.main:create_app --factory --port 8001   # its own terminal
uv run --env-file .env --package wallet-service uvicorn wallet.main:create_app --factory
```

`docker rm -f -v wallet-db` deletes that database. Docker Compose also reads a `.env` in the repository root.

## Test

From the repository root, with Docker running:

```bash
uv sync --all-packages
uv run --directory services/wallet pytest
```

| Folder | Content |
| :--- | :--- |
| `tests/unit` | pure rules, no database |
| `tests/integration` | schema, grants, migrations, idempotency; the antifraud client against a misbehaving server |
| `tests/api` | every route over HTTP with a real database |
| `tests/web` | the HTML routes: session, origin check, forms, one-time keys |
| `tests/contract` | Pact consumer; writes `pacts/wallet-antifraud.json` in the repository root |
| `tests/property` | Hypothesis state machine |
| `tests/fuzz` | Schemathesis over the OpenAPI schema |
| `tests/ui` | Playwright journeys, axe-core and visual snapshots; run on their own, below |

Browser tests:

```bash
uv run playwright install chromium firefox webkit
uv run --directory services/wallet pytest tests/ui -m "not visual" --browser chromium
uv run --directory services/wallet pytest tests/ui -m visual --browser chromium --browser-image
```

The visual tests use the browser of a pinned Docker image, so the pictures are the same on every machine. After an intended change of the look, add `--update-baselines` and review the new pictures in `tests/ui/baselines`.
