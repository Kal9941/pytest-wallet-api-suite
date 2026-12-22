# antifraud-service

Part of [pytest Wallet API Suite](../../README.md), where the architecture, the tests and the pipeline are explained.

## Purpose

Says whether a transfer looks safe. It is stateless: no database, and a decision depends only on the three facts in the request, none of which identifies a person. [wallet-service](../wallet/README.md) is its only client. In the Pact contract it is the **provider**.

## Routes

| Route | Answer |
| :--- | :--- |
| `POST /v1/assessments` | `{"decision": "approved" \| "denied", "reasons": [...]}` |
| `GET /health` | `{"status": "ok"}` |

Request: `{"amount_cents": 100001, "account_age_seconds": 3600, "first_transfer_to_recipient": false}`

| Reason | Denies when |
| :--- | :--- |
| `new_account_high_amount` | the account is younger than 24 h and the amount is above R$ 1.000 |
| `first_transfer_high_amount` | it is the first transfer to that recipient and the amount is above R$ 3.000 |

## Run

It starts with the stack (`docker compose up --build` in the repository root) and is reachable only inside the Docker network. Alone, on port 8001:

```bash
uv run --package antifraud-service uvicorn antifraud.main:create_app --factory --port 8001
```

## Test

From the repository root. The wallet's contract test runs first, because it writes the Pact file verified here:

```bash
uv sync --all-packages
uv run --directory services/wallet pytest tests/contract
uv run --directory services/antifraud pytest
```
