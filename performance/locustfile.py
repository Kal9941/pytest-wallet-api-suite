"""One minute of ordinary traffic: customers moving money while other people log in.

The limits of the product stay on, so each customer keeps a human pace: under 30 transfers a
minute, and small amounts. ``limits.py`` and ``gate.py`` decide whether the run passes.
"""

import json
import sys
from collections import Counter
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from itertools import cycle
from pathlib import Path
from typing import Any
from uuid import uuid4

import requests
from locust import FastHttpUser, between, constant_throughput, events, task
from locust.env import Environment

from gate import Measured, reasons, table
from limits import LIMITS

CUSTOMERS = 24  # with the 4 people who log in: 28 signups, and one address may make 30 an hour
LOGINS_PER_SECOND = 4
PASSWORD = "correct horse"  # noqa: S105  # throwaway accounts of a throwaway database
OPENING_CENTS = 100_000
STEP_CENTS = 100
# What is bought pays for the way back: 1000 cents of real are at least 100 cents of dollar.
CONVERSIONS = (("BRL", "USD", 1_000), ("USD", "BRL", 100))
RESULTS = Path(__file__).parent / "results"


@dataclass(frozen=True)
class Account:
    email: str
    token: str
    pays_to: str


confirmed: Counter[str] = Counter()  # what the API answered with 201
customers: list[Account] = []
login_emails: list[str] = []


def money_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}", "Idempotency-Key": uuid4().hex}


def confirm_deposit(cents: int) -> None:
    confirmed["deposits"] += 1
    confirmed["deposited_cents"] += cents


def prepare(environment: Environment, **_: Any) -> None:
    """Before the clock starts. Without accounts there is no load: stop at once, in red."""
    for old in RESULTS.glob("*"):
        old.unlink()
    try:
        open_accounts(str(environment.host))
    except requests.RequestException as exc:
        sys.exit(f"The accounts could not be created: {exc}")


def open_accounts(host: str) -> None:
    with requests.Session() as http:

        def post(path: str, body: dict[str, Any], headers: dict[str, str] | None = None) -> Any:
            r = http.post(f"{host}{path}", json=body, headers=headers, timeout=10)
            r.raise_for_status()
            return r.json()

        emails = [f"{uuid4().hex}@example.com" for _ in range(CUSTOMERS + LOGINS_PER_SECOND)]
        for email in emails:
            post("/v1/auth/signup", {"name": "Load", "email": email, "password": PASSWORD})
        paying = emails[:CUSTOMERS]
        for email, pays_to in zip(paying, paying[1:] + paying[:1], strict=True):
            session = post("/v1/auth/login", {"email": email, "password": PASSWORD})
            token = session["access_token"]
            post("/v1/wallet/deposits", {"amount_cents": OPENING_CENTS}, money_headers(token))
            confirm_deposit(OPENING_CENTS)
            customers.append(Account(email, token, pays_to))
        login_emails.extend(emails[CUSTOMERS:])


# FastHttpUser sends headers and body in one packet. In two, as HttpUser does, Docker's port proxy
# can hold the second for 40 ms, and the gate would measure that instead of the service.
class Customer(FastHttpUser):
    fixed_count = CUSTOMERS
    wait_time = between(0.75, 0.95)

    def on_start(self) -> None:
        self.me = customers.pop()
        self.reads = {"Authorization": f"Bearer {self.me.token}"}
        self.pairs = cycle(CONVERSIONS)
        loop = [self.balance, self.statement, self.transfer]
        # Three deposits: with one, p95 was the fourth slowest of 72 requests, which is only noise.
        once = [*loop * 2, self.deposit, self.convert]
        once = [*once, *once, *loop, self.deposit]
        self.steps: Iterator[Callable[[], None]] = cycle(once)

    @task
    def next_step(self) -> None:
        next(self.steps)()

    def balance(self) -> None:
        self.client.get("/v1/wallet", headers=self.reads, name="balance")

    def statement(self) -> None:
        self.client.get("/v1/wallet/statement", headers=self.reads, name="statement")

    def deposit(self) -> None:
        if self.create("deposit", "/v1/wallet/deposits", {"amount_cents": STEP_CENTS}):
            confirm_deposit(STEP_CENTS)

    def transfer(self) -> None:
        body = {"to_key": self.me.pays_to, "amount_cents": STEP_CENTS}
        if self.create("transfer", "/v1/transfers", body):
            confirmed["transfers"] += 1

    def convert(self) -> None:
        """Ask the price and accept it, there and back again: far below 30 quotes a minute."""
        source, target, cents = next(self.pairs)
        body = {"from_currency": source, "to_currency": target, "amount_cents": cents}
        quote = self.create("quote", "/v1/quotes", body)
        if quote and self.create("convert", "/v1/conversions", {"quote_id": quote["id"]}):
            confirmed["conversions"] += 1

    def create(self, name: str, path: str, body: dict[str, Any]) -> dict[str, Any] | None:
        """What the API created, or None after a failure."""
        headers = money_headers(self.me.token)
        with self.client.post(
            path, json=body, headers=headers, name=name, catch_response=True
        ) as r:
            if r.status_code != 201:
                r.failure(f"expected 201, got {r.status_code}: {r.text[:200]}")
                return None
            created: dict[str, Any] = r.json()
            return created


class LoginUser(FastHttpUser):
    """The same few people logging in at a constant rate; a correct login has no limit."""

    fixed_count = LOGINS_PER_SECOND
    wait_time = constant_throughput(1)

    def on_start(self) -> None:
        self.email = login_emails.pop()

    @task
    def login(self) -> None:
        body = {"email": self.email, "password": PASSWORD}
        self.client.post("/v1/auth/login", json=body, name="login")


def measure(environment: Environment) -> dict[str, Measured]:
    return {
        entry.name: Measured(
            requests=entry.num_requests,
            failures=entry.num_failures,
            p50_ms=entry.get_response_time_percentile(0.5),
            p95_ms=entry.get_response_time_percentile(0.95),
        )
        for entry in environment.stats.entries.values()
    }


def decide(environment: Environment, **_: Any) -> None:
    measured = measure(environment)
    found = reasons(measured, LIMITS)
    if environment.runner and environment.runner.exceptions:
        found.append(f"the load itself raised {len(environment.runner.exceptions)} exception(s)")
    result = table(measured, LIMITS)
    verdict = [f"- {reason}" for reason in found] or ["Every route is within its limit."]
    RESULTS.mkdir(exist_ok=True)
    summary = "\n".join(["## Load on the Compose stack", "", result, "", *verdict, ""])
    (RESULTS / "summary.md").write_text(summary, encoding="utf-8")
    load: dict[str, Any] = {k: confirmed[k] for k in ("deposits", "transfers", "conversions")}
    load["deposited"] = {"BRL": confirmed["deposited_cents"]}
    (RESULTS / "load.json").write_text(json.dumps(load), encoding="utf-8")
    print(summary)
    environment.process_exit_code = 1 if found else 0


events.init.add_listener(prepare)
events.quitting.add_listener(decide)
