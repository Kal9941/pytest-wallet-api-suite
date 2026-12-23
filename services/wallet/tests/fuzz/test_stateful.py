"""Random workflows over the OpenAPI links: deposit, transfer, statement, receipt, quote,
conversion."""

from collections import Counter
from collections.abc import Callable
from typing import Any

import pytest
from hypothesis import settings

from tests.factories import bearer
from tests.fuzz.conftest import excluded_checks, prepare_case

pytestmark = pytest.mark.fuzz


def test_workflows_follow_the_links(
    api_schema: Any, new_payer: Callable[[], str], receiver_email: str
) -> None:
    receipts: Counter[int] = Counter()
    deposits: Counter[int] = Counter()
    conversions: Counter[int] = Counter()
    base: Any = api_schema.exclude(path_regex="^/v1/auth/").as_state_machine()

    class Workflow(base):  # type: ignore[misc]
        token: str

        def setup(self) -> None:
            # A new payer per scenario: state shared between scenarios would make replays differ.
            self.token = new_payer()

        def before_call(self, case: Any) -> None:
            prepare_case(case, receiver_email)
            positive = str(case.meta.generation.mode) == "positive"
            if case.operation.path == "/v1/quotes" and positive:  # one the payer can afford
                case.body["amount_cents"] = case.body["amount_cents"] % 1_000 + 100
                case.body.update(from_currency="BRL", to_currency="USD")

        def get_call_kwargs(self, case: Any) -> dict[str, Any]:
            # Not in before_call: there the token would pass for a generated (invalid) one.
            return {"headers": bearer(self.token)}

        def after_call(self, response: Any, case: Any) -> None:
            if case.operation.path == "/v1/transfers/{transfer_id}":
                receipts[response.status_code] += 1
            if case.operation.path == "/v1/wallet/deposits":
                deposits[response.status_code] += 1
            if case.operation.path == "/v1/conversions":
                conversions[response.status_code] += 1

        def validate_response(
            self, response: Any, case: Any, additional_checks: Any = None, **kwargs: Any
        ) -> None:
            case.validate_response(
                response,
                additional_checks=additional_checks,
                excluded_checks=excluded_checks(case),
                transport_kwargs=kwargs or None,
                recorder=self.recorder,
            )

    Workflow.run(settings=settings(stateful_step_count=8))
    assert receipts[200] > 0, f"no workflow ever opened a receipt: {receipts}"
    assert deposits[201] > 0, f"no workflow ever made a deposit: {deposits}"
    assert conversions[201] > 0, f"no workflow ever converted a quote: {conversions}"
