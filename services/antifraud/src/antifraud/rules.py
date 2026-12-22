"""The risk rules. Stateless: a decision depends only on the facts the caller sends."""

NEW_ACCOUNT_SECONDS = 24 * 60 * 60
NEW_ACCOUNT_MAX_CENTS = 100_000  # R$ 1.000
FIRST_TRANSFER_MAX_CENTS = 300_000  # R$ 3.000


def assess(
    amount_cents: int, account_age_seconds: int, first_transfer_to_recipient: bool
) -> list[str]:
    """Reason codes of every rule that denies the transfer; empty means approved."""
    reasons = []
    if account_age_seconds < NEW_ACCOUNT_SECONDS and amount_cents > NEW_ACCOUNT_MAX_CENTS:
        reasons.append("new_account_high_amount")
    if first_transfer_to_recipient and amount_cents > FIRST_TRANSFER_MAX_CENTS:
        reasons.append("first_transfer_high_amount")
    return reasons
