import pytest
from pydantic import ValidationError

from fnsadapter.api.schemas import BindUserRequest


def test_bind_request_normalizes_phone_and_permissions() -> None:
    request = BindUserRequest(
        full_name=" Иванов Иван ",
        inn="123456789012",
        phone="+79990000001",
        permissions=["INCOME_LIST", "INCOME_LIST"],
    )
    assert request.full_name == "Иванов Иван"
    assert request.phone == "79990000001"
    assert [p.value for p in request.permissions] == ["INCOME_LIST"]


def test_bind_request_rejects_unknown_permission() -> None:
    with pytest.raises(ValidationError):
        BindUserRequest(full_name="Иванов", inn="123456789012", phone="79990000001", permissions=["UNKNOWN"])
