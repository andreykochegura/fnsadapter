from datetime import datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, field_validator

from fnsadapter.domain.entities import ConnectionStatus, Permission


def validate_inn(value: str) -> str:
    if len(value) != 12 or not value.isascii() or not value.isdigit():
        raise ValueError("INN must contain 12 digits")
    return value


INN = Annotated[str, AfterValidator(validate_inn)]


class BindUserRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    full_name: str = Field(..., min_length=1, max_length=256, description="ФИО самозанятого")
    inn: INN = Field(..., description="ИНН, переданный внутренней системой для идентификации заявки")
    phone: str = Field(..., description="Номер телефона, указанный в приложении «Мой налог»")
    permissions: list[Permission] = Field(..., min_length=1, description="Запрашиваемые партнёрские разрешения")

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
        if Permission.INCOME_REGISTRATION in value:
            raise ValueError("INCOME_REGISTRATION cannot be requested by the partner")
        return list(dict.fromkeys(value))


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    inn: INN = Field(..., description="ИНН самозанятого")
    full_name: str = Field(..., description="ФИО самозанятого")
    phone: str = Field(..., description="Номер телефона")
    status: ConnectionStatus = Field(..., description="Текущий статус привязки")
    permissions: list[Permission] = Field(..., description="Подтверждённые партнёрские разрешения")


class UserHistoryItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    created_at: datetime = Field(..., description="Время записи")
    direction: Literal["INCOMING", "OUTGOING"]
    method_name: str = Field(..., description="Имя SOAP-операции")
    related_message_id: str | None = None
    http_status: int | None = None
    soap_status: str | None = None
    error_text: str | None = None
    payload: str | None = Field(default=None, description="Полный XML запроса или ответа")


class UserHistoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    inn: INN = Field(..., description="ИНН самозанятого")
    items: list[UserHistoryItem] = Field(description="История SOAP-обмена")
