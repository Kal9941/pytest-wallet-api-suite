# wallet-service

Part of [pytest Wallet API Suite](../../README.md), where the architecture, the tests and the pipeline are explained.

## Purpose

Accounts, balances and transfers. It owns the PostgreSQL database and asks [antifraud-service](../antifraud/README.md) before every transfer. In the Pact contract it is the **consumer**.

## Routes

| Area | Routes |
| :--- | :--- |
| Accounts | `POST /v1/auth/signup` · `/login` · `/refresh` · `/logout` · `GET /v1/me` |
| Wallet | `GET /v1/wallet` · `POST /v1/wallet/deposits` · `GET /v1/wallet/statement` |
| Transfers | `GET /v1/keys/{key}` · `POST /v1/transfers` · `GET /v1/transfers/{transfer_id}` |
| Operations | `GET /health` · OpenAPI at `/docs` |

Deposits and transfers require an `Idempotency-Key` header. Every error is an RFC 9457 problem document with a stable `code`.

## Run

From the repository root: `docker compose up --build`, then http://localhost:8000. To run it outside Docker, the settings are described in [`.env.example`](../../.env.example).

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
| `tests/contract` | Pact consumer; writes `pacts/wallet-antifraud.json` in the repository root |
| `tests/property` | Hypothesis state machine |
| `tests/fuzz` | Schemathesis over the OpenAPI schema |
