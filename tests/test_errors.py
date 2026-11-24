import pytest
from budgetgate import BudgetError
from budgetgate.errors import STORE_ERRORS, error_from_reply
from budgetgate.messages import ErrorReply, ProtocolError, ProtocolErrorCode

OTHER_CODES = [code for code in ProtocolErrorCode if code not in STORE_ERRORS.values()]


@pytest.mark.parametrize(
    ("exc_type", "code"),
    list(STORE_ERRORS.items()),
    ids=[exc.__name__ for exc in STORE_ERRORS],
)
def test_store_codes_map_back_to_store_exceptions(
    exc_type: type[BudgetError], code: ProtocolErrorCode
) -> None:
    """error_from_reply is the inverse of STORE_ERRORS."""
    exc = error_from_reply(ErrorReply(id=1, code=code, message="m"))

    assert type(exc) is exc_type
    assert str(exc) == "m"


@pytest.mark.parametrize("code", OTHER_CODES)
def test_other_codes_become_protocol_errors(code: ProtocolErrorCode) -> None:
    """Protocol-level and unrecognised codes become ProtocolError, keeping the details."""
    exc = error_from_reply(ErrorReply(id=1, code=code, message="m"))

    assert isinstance(exc, ProtocolError)
    assert (exc.code, exc.message, exc.request_id) == (code, "m", 1)
