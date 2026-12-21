"""Every operation, with inputs nobody hand-picked, answers what its OpenAPI says."""

from collections.abc import Callable
from typing import Any

import pytest
import schemathesis

from tests.factories import bearer
from tests.fuzz.conftest import excluded_checks, prepare_case

pytestmark = pytest.mark.fuzz

schema = schemathesis.pytest.from_fixture("api_schema")


@schema.parametrize()
def test_api_matches_its_contract(
    case: Any, new_payer: Callable[[], str], receiver_email: str
) -> None:
    path = case.operation.path
    if path.startswith("/v1/auth/") or path == "/health":
        case.call_and_validate(excluded_checks=excluded_checks(case))
        return
    prepare_case(case, receiver_email)
    case.call_and_validate(headers=bearer(new_payer()), excluded_checks=excluded_checks(case))
