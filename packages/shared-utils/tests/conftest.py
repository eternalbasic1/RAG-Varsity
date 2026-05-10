import pytest
from shared_utils.logging import set_correlation_id

@pytest.fixture(autouse=True)
def _reset_correlation_id():
    """Reset correlation ID after each test to prevent leakage."""
    yield
    set_correlation_id("")
