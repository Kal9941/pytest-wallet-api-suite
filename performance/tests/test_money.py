"""The money check: what the database holds against what the load was told."""

from dataclasses import replace

import pytest

from money import Facts, Load, Wallet, problems

pytestmark = pytest.mark.unit

FACTS = Facts(
    wallets=(Wallet("a", balance_cents=700, ledger_cents=700), Wallet("b", 1300, 1300)),
    deposits=2,
    deposited_cents=2000,
    transfers=3,
    unmatched_transfers=0,
)
LOAD = Load(deposits=2, deposited_cents=2000, transfers=3)


def test_money_that_adds_up_has_no_problem() -> None:
    assert problems(FACTS, LOAD) == []


def test_a_balance_that_differs_from_its_ledger_is_named() -> None:
    wallets = (Wallet("a", 701, 700), Wallet("b", 1299, 1299), Wallet("c", 0, 1))
    assert problems(replace(FACTS, wallets=wallets), LOAD) == [
        "wallet a: balance 701, ledger 700",
        "wallet c: balance 0, ledger 1",
    ]


def test_total_must_equal_the_deposits() -> None:
    wallets = (Wallet("a", 700, 700), Wallet("b", 1299, 1299))
    assert problems(replace(FACTS, wallets=wallets), LOAD) == [
        "total of the balances is 1999, deposits are 2000"
    ]


def test_a_negative_balance_is_named() -> None:
    wallets = (Wallet("a", -1, -1), Wallet("b", 2001, 2001))
    assert problems(replace(FACTS, wallets=wallets), LOAD) == ["wallet a: negative balance -1"]


def test_a_transfer_that_did_not_move_its_amount_is_counted() -> None:
    assert problems(replace(FACTS, unmatched_transfers=2), LOAD) == [
        "2 transfer(s) without exactly one debit and one credit of their amount"
    ]


@pytest.mark.parametrize(
    ("load", "problem"),
    [
        (replace(LOAD, transfers=4), "transfers: 4 confirmed to the clients, 3 stored"),
        (replace(LOAD, deposits=3), "deposits: 3 confirmed to the clients, 2 stored"),
        (
            replace(LOAD, deposited_cents=2001),
            "deposited cents: 2001 confirmed to the clients, 2000 stored",
        ),
    ],
    ids=["transfers", "deposits", "cents"],
)
def test_confirmed_money_that_is_not_stored(load: Load, problem: str) -> None:
    assert problems(FACTS, load) == [problem]


def test_more_stored_than_confirmed_points_at_a_used_database() -> None:
    (problem,) = problems(FACTS, replace(LOAD, transfers=2))
    assert problem == (
        "transfers: 2 confirmed to the clients, 3 stored; was the database empty before the load?"
    )


def test_an_empty_database_is_a_problem() -> None:
    assert problems(Facts((), 0, 0, 0, 0), Load(0, 0, 0)) == [
        "no wallet found: nothing was checked"
    ]
