"""After the load: is every cent where it should be?

Reads PostgreSQL inside the Compose network, never the API: the API is what is being checked.
"""

import json
import subprocess
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

NOTHING = "no wallet found: nothing was checked"
LOAD_FILE = Path(__file__).parent / "results" / "load.json"

QUERY = """
SELECT json_build_object(
  'wallets', (SELECT coalesce(json_agg(json_build_array(w.id, w.currency, w.balance_cents,
                (SELECT coalesce(sum(amount_cents), 0) FROM ledger_entries WHERE wallet_id = w.id)
              ) ORDER BY w.id), '[]') FROM wallets w),
  'deposits', (SELECT count(*) FROM ledger_entries WHERE type = 'deposit'),
  'deposited', (SELECT coalesce(json_object_agg(currency, cents), '{}') FROM (
     SELECT w.currency, sum(e.amount_cents) AS cents
     FROM ledger_entries e JOIN wallets w ON w.id = e.wallet_id
     WHERE e.type = 'deposit' GROUP BY w.currency) d),
  'transfers', (SELECT count(*) FROM transfers),
  'unmatched_transfers', (SELECT count(*) FROM transfers t WHERE
    (SELECT coalesce(json_agg(json_build_array(e.wallet_id, e.type, e.amount_cents)
                              ORDER BY e.amount_cents), '[]')
     FROM ledger_entries e WHERE e.transfer_id = t.id)::jsonb
    <> json_build_array(json_build_array(t.from_wallet_id, 'transfer_out', -t.amount_cents),
                        json_build_array(t.to_wallet_id, 'transfer_in', t.amount_cents))::jsonb),
  'conversions', (SELECT count(*) FROM conversions),
  'unmatched_conversions', (SELECT count(*) FROM conversions c JOIN quotes q ON q.id = c.quote_id
    WHERE ARRAY(SELECT concat_ws(' ', w.user_id, w.currency, e.type, e.amount_cents) AS side
                FROM ledger_entries e JOIN wallets w ON w.id = e.wallet_id
                WHERE e.conversion_id = c.id ORDER BY side)
    IS DISTINCT FROM ARRAY(SELECT side FROM (VALUES
      (concat_ws(' ', q.user_id, q.from_currency, 'convert_out', -q.from_cents)),
      (concat_ws(' ', q.from_currency, 'convert_in', q.from_cents)),
      (concat_ws(' ', q.to_currency, 'convert_out', -q.to_cents)),
      (concat_ws(' ', q.user_id, q.to_currency, 'convert_in', q.to_cents))) v (side)
      ORDER BY side)))
"""


@dataclass(frozen=True)
class Wallet:
    id: str
    currency: str
    balance_cents: int | None  # None: the house, which is only the sum of its entries
    ledger_cents: int


@dataclass(frozen=True)
class Facts:
    """What the database holds."""

    wallets: tuple[Wallet, ...]
    deposits: int
    deposited: dict[str, int]  # cents by currency
    transfers: int
    unmatched_transfers: int
    conversions: int
    unmatched_conversions: int


@dataclass(frozen=True)
class Load:
    """What the API confirmed to the clients with a 201."""

    deposits: int
    deposited: dict[str, int]  # cents by currency
    transfers: int
    conversions: int


def ledger_problems(facts: Facts) -> list[str]:
    """What is wrong inside the database, whoever put the money there."""
    people = [(w, w.balance_cents) for w in facts.wallets if w.balance_cents is not None]
    if not people:
        return [NOTHING]
    found = []
    for w, balance in people:
        if balance != w.ledger_cents:
            found.append(
                f"wallet {w.id} ({w.currency}): balance {balance}, ledger {w.ledger_cents}"
            )
        if balance < 0:
            found.append(f"wallet {w.id} ({w.currency}): negative balance {balance}")
    # When single wallets are already wrong, their lines explain the totals.
    if not found:
        held = Counter[str]()
        for w in facts.wallets:
            held[w.currency] += w.ledger_cents
        for currency in sorted(held.keys() | facts.deposited):
            total, deposited = held[currency], facts.deposited.get(currency, 0)
            if total != deposited:
                found.append(
                    f"{currency}: all wallets and the house hold {total}, deposits are {deposited}"
                )
    if facts.unmatched_transfers:
        found.append(
            f"{facts.unmatched_transfers} transfer(s) without exactly one debit and one credit "
            "of their amount"
        )
    if facts.unmatched_conversions:
        found.append(
            f"{facts.unmatched_conversions} conversion(s) without exactly the four entries "
            "of their quote"
        )
    return found


def problems(facts: Facts, load: Load) -> list[str]:
    found = ledger_problems(facts)
    if found == [NOTHING]:
        return found
    for what, confirmed, stored in (
        ("deposits", load.deposits, facts.deposits),
        *(
            (f"deposited cents of {c}", load.deposited.get(c, 0), facts.deposited.get(c, 0))
            for c in sorted(load.deposited.keys() | facts.deposited)
        ),
        ("transfers", load.transfers, facts.transfers),
        ("conversions", load.conversions, facts.conversions),
    ):
        if confirmed != stored:
            hint = "; was the database empty before the load?" if stored > confirmed else ""
            found.append(f"{what}: {confirmed} confirmed to the clients, {stored} stored{hint}")
    return found


def read_facts() -> Facts:
    command = ["docker", "compose", "exec", "-T", "postgres"]
    command += ["psql", "-U", "wallet", "-d", "wallet", "-v", "ON_ERROR_STOP=1", "-Atc", QUERY]
    # From the root: a relative COMPOSE_FILE is read from the working directory.
    root = Path(__file__).parent.parent
    out = subprocess.run(  # noqa: S603
        command, cwd=root, check=True, stdout=subprocess.PIPE, text=True
    ).stdout
    row = json.loads(out)
    wallets = tuple(Wallet(*w) for w in row.pop("wallets"))
    return Facts(wallets=wallets, **row)


def main() -> int:
    facts = read_facts()
    if "--ledger-only" in sys.argv[1:]:  # after the security scan, where no load ran
        found = ledger_problems(facts)
    else:
        found = problems(facts, Load(**json.loads(LOAD_FILE.read_text(encoding="utf-8"))))
    for problem in found:
        print(f"MONEY {problem}")
    if not found:
        print(
            f"OK {len(facts.wallets)} wallets, {facts.deposits} deposits, "
            f"{facts.transfers} transfers and {facts.conversions} conversions: "
            "every cent accounted for"
        )
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
