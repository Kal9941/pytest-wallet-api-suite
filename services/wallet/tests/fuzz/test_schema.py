"""Every operation, with inputs nobody hand-picked, answers what its OpenAPI says."""

from collections.abc import Callable
from typing import Any

import pytest
import schemathesis

from tests.factories import bearer
from tests.fuzz.conftest import excluded_checks, feed_credentials, feed_quote, prepare_case

pytestmark = pytest.mark.fuzz

schema = schemathesis.pytest.from_fixture("api_schema")


@schema.parametrize()
def test_api_matches_its_contract(
    case: Any, api_client: Any, new_payer: Callable[[], str], receiver_email: str
) -> None:
    path = case.operation.path
    success = feed_credentials(case, api_client, receiver_email)
    if path.startswith("/v1/auth/") or path == "/health":
        response = case.call_and_validate(excluded_checks=excluded_checks(case))
    else:
        prepare_case(case, receiver_email)
        token = new_payer()
        success = success or feed_quote(case, api_client, token)
        response = case.call_and_validate(
            headers=bearer(token), excluded_checks=excluded_checks(case)
        )
    assert success in (None, response.status_code), response.text
