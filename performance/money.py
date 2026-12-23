"""After the load: is every cent where it should be?

Reads PostgreSQL inside the Compose network, never the API: the API is what is being checked.
"""

import json
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

LOAD_FILE = Path(__file__).parent / "results" / "load.json"

QUERY = """
SELECT json_build_object(
  'wallets', (SELECT coalesce(json_agg(json_build_array(w.id, w.balance_cents,
                (SELECT coalesce(sum(amount_cents), 0) FROM ledger_entries WHERE wallet_id = w.id)
              ) ORDER BY w.id), '[]') FROM wallets w),
  'deposits', (SELECT count(*) FROM ledger_entries WHERE type = 'deposit'),
  'deposited_cents', (SELECT coalesce(sum(amount_cents), 0) FROM ledger_entries
                      WHERE type = 'deposit'),
  'transfers', (SELECT count(*) FROM transfers),
  'unmatched_transfers', (SELECT count(*) FROM transfers t WHERE
    (SELECT coalesce(json_agg(json_build_array(e.wallet_id, e.type, e.amount_cents)
                              ORDER BY e.amount_cents), '[]')
     FROM ledger_entries e WHERE e.transfer_id = t.id)::jsonb
    <> json_build_array(json_build_array(t.from_wallet_id, 'transfer_out', -t.amount_cents),
                        json_build_array(t.to_wallet_id, 'transfer_in', t.amount_cents))::jsonb))
"""


@dataclass(frozen=True)
class Wallet:
    id: str
    balance_cents: int
    ledger_cents: int


@dataclass(frozen=True)
class Facts:
    """What the database holds."""

    wallets: tuple[Wallet, ...]
    deposits: int
    deposited_cents: int
    transfers: int
    unmatched_transfers: int


@dataclass(frozen=True)
class Load:
    """What the API confirmed to the clients with a 201."""

    deposits: int
    deposited_cents: int
    transfers: int


def problems(facts: Facts, load: Load) -> list[str]:
    if not facts.wallets:
        return ["no wallet found: nothing was checked"]
    found = []
    for w in facts.wallets:
        if w.balance_cents != w.ledger_cents:
            found.append(f"wallet {w.id}: balance {w.balance_cents}, ledger {w.ledger_cents}")
        if w.balance_cents < 0:
            found.append(f"wallet {w.id}: negative balance {w.balance_cents}")
    total = sum(w.balance_cents for w in facts.wallets)
    # When single wallets are already wrong, their lines explain the total.
    if total != facts.deposited_cents and not found:
        found.append(f"total of the balances is {total}, deposits are {facts.deposited_cents}")
    if facts.unmatched_transfers:
        found.append(
            f"{facts.unmatched_transfers} transfer(s) without exactly one debit and one credit "
            "of their amount"
        )
    for what, confirmed, stored in (
        ("deposits", load.deposits, facts.deposits),
        ("deposited cents", load.deposited_cents, facts.deposited_cents),
        ("transfers", load.transfers, facts.transfers),
    ):
        if confirmed != stored:
            hint = "; was the database empty before the load?" if stored > confirmed else ""
            found.append(f"{what}: {confirmed} confirmed to the clients, {stored} stored{hint}")
    return found


def read_facts() -> Facts:
    command = ["docker", "compose", "exec", "-T", "postgres"]
    command += ["psql", "-U", "wallet", "-d", "wallet", "-v", "ON_ERROR_STOP=1", "-Atc", QUERY]
    out = subprocess.run(command, check=True, stdout=subprocess.PIPE, text=True).stdout  # noqa: S603
    row = json.loads(out)
    wallets = tuple(Wallet(*w) for w in row.pop("wallets"))
    return Facts(wallets=wallets, **row)


def main() -> int:
    facts = read_facts()
    found = problems(facts, Load(**json.loads(LOAD_FILE.read_text(encoding="utf-8"))))
    for problem in found:
        print(f"MONEY {problem}")
    if not found:
        print(
            f"OK {len(facts.wallets)} wallets, {facts.deposits} deposits and "
            f"{facts.transfers} transfers: every cent accounted for"
        )
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
