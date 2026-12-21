import pytest


@pytest.fixture(autouse=True)
def _clean(clean_db: None) -> None:
    """Truncate every table after each test in this package."""
