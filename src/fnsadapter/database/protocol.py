from collections.abc import Sequence
from typing import Protocol

from fnsadapter.core.config import get_settings
from fnsadapter.database.firebird.protocol import FirebirdDatabase
from fnsadapter.domain.entities import (
    AuditRecord,
    BindData,
    QueueTask,
    TaskType,
    User,
    UserHistory,
)


class Database(Protocol):
    def bootstrap(self) -> None: ...

    def migrate(self) -> None: ...

    def claim_task(self, worker_id: str, lease_seconds: float) -> QueueTask | None: ...

    def reserve_global_slot(self, interval_seconds: float) -> float: ...

    def complete_task(self, task_id: int) -> None: ...

    def reschedule_task(self, task_id: int, *, task_type: TaskType, fns_message_id: str | None, delay_seconds: float) -> None: ...

    def retry_task(self, task_id: int, *, delay_seconds: float, error: str) -> None: ...

    def fail_task(self, task_id: int, error: str) -> None: ...

    def get_user(self, inn: str) -> User: ...

    def bind_user(self, *, full_name: str, requested_inn: str, phone: str, permissions: Sequence[str]) -> None: ...

    def get_bind_data(self, user_id: int) -> BindData: ...

    def start_user_binding(self, user_id: int, message_id: str) -> None: ...

    def complete_user(self, user_id: int, inn: str, permissions: Sequence[str]) -> None: ...

    def fail_user(self, user_id: int, error: str) -> None: ...

    def write_audit(self, record: AuditRecord) -> None: ...

    def get_user_history(self, inn: str) -> UserHistory: ...


DATABASE_ENGINES = {
    "firebird": FirebirdDatabase,
}


def get_database() -> Database:
    engine = get_settings().database_engine
    try:
        factory = DATABASE_ENGINES[engine]
    except KeyError:
        raise ValueError(f"Unsupported database engine: {engine!r}") from None

    return factory()
