from pydantic import BaseModel, ConfigDict, Field, field_validator

from fnsadapter.domain.entities import ConnectionStatus, Permission


class BindUserRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    full_name: str = Field(min_length=1, max_length=256)
    inn: str = Field(pattern=r"^[0-9]{12}$")
    phone: str
    permissions: list[Permission] = Field(min_length=1)

    @field_validator("phone")
    @classmethod
    def normalize_phone(cls, value: str) -> str:
        digits = value.removeprefix("+")
        if not (digits.isascii() and digits.isdigit() and 10 <= len(digits) <= 15):
            raise ValueError("phone must contain 10-15 digits, optionally prefixed with '+'")
        return digits

    @field_validator("permissions")
    @classmethod
    def unique_permissions(cls, value: list[Permission]) -> list[Permission]:
        return list(dict.fromkeys(value))


class GetUserRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    inn: str = Field(pattern=r"^[0-9]{12}$")


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    inn: str
    full_name: str
    phone: str
    status: ConnectionStatus
    permissions: list[Permission]
