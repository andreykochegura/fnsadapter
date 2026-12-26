from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum


class Permission(StrEnum):
    PAYMENT_INFORMATION = "PAYMENT_INFORMATION"
    TAX_PAYMENT = "TAX_PAYMENT"
    INCOME_LIST = "INCOME_LIST"
    INCOME_SUMMARY = "INCOME_SUMMARY"
    CANCEL_INCOME = "CANCEL_INCOME"
    CANCEL_ANY_INCOME = "CANCEL_ANY_INCOME"
    TAXPAYER_UPDATE = "TAXPAYER_UPDATE"
    PERMISSIONS_MGMT = "PERMISSIONS_MGMT"
    INCOME_REGISTRATION = "INCOME_REGISTRATION"


class TaskType(StrEnum):
    SEND_MESSAGE = "SEND_MESSAGE"
    GET_MESSAGE = "GET_MESSAGE"
    GET_BIND_PARTNER_STATUS = "GET_BIND_PARTNER_STATUS"


class ConnectionStatus(StrEnum):
    PENDING = "PENDING"
    IN_PROGRESS = "IN_PROGRESS"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


@dataclass(frozen=True, slots=True)
class User:
    inn: str
    full_name: str
    phone: str
    status: ConnectionStatus
    permissions: tuple[Permission, ...]


@dataclass(frozen=True, slots=True)
class QueueTask:
    id: int
    user_id: int
    task_type: TaskType
    attempt_count: int
    max_attempts: int
    fns_message_id: str | None


@dataclass(frozen=True, slots=True)
class NextStep:
    task_type: TaskType
    delay_seconds: float = 0.0
    fns_message_id: str | None = None


@dataclass(frozen=True, slots=True)
class BindData:
    phone: str
    permissions: tuple[Permission, ...]


class Direction(StrEnum):
    OUTGOING = "OUTGOING"
    INCOMING = "INCOMING"


@dataclass(frozen=True, slots=True)
class AuditRecord:
    direction: Direction
    method_name: str
    payload: str | None
    correlation_id: str
    endpoint: str
    created_at: datetime
    related_user_id: int | None = None
    related_message_id: str | None = None
    http_status: int | None = None
    soap_status: str | None = None
    error_text: str | None = None
    duration_ms: int | None = None
    attempt_no: int | None = None


@dataclass(frozen=True, slots=True)
class UserHistory:
    inn: str
    items: list[AuditRecord]

