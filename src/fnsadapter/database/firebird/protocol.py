from collections.abc import Sequence
from typing import Any

from firebird.driver import Connection, DatabaseError, connect

from fnsadapter.core.config import get_settings
from fnsadapter.database.firebird.bootstrap.runner import bootstrap
from fnsadapter.database.firebird.migrate.runner import migrate
from fnsadapter.database.firebird.tools import get_dsn, load_query
from fnsadapter.domain.entities import (
    AuditRecord,
    BindData,
    ConnectionStatus,
    Direction,
    Permission,
    QueueTask,
    TaskType,
    User,
    UserHistory,
)
from fnsadapter.domain.exceptions import UserAlreadyBoundError, UserNotFoundError

UNIQUE_VIOLATION_SQLCODE = -803

INSERT_USER = load_query("users/insert_user.sql")
SELECT_USER_BY_INN = load_query("users/select_user_by_inn.sql")
SELECT_USER_PHONE = load_query("users/select_user_phone.sql")
UPDATE_USER_BINDING_STARTED = load_query("users/update_binding_started.sql")
UPDATE_USER_COMPLETE_AND_INN = load_query("users/update_user_complete_and_inn.sql")
UPDATE_USER_FAIL = load_query("users/update_user_fail.sql")

INSERT_USER_PERMISSION = load_query("permissions/insert_user_permission.sql")
SELECT_USER_PERMISSIONS = load_query("permissions/select_user_permissions.sql")
DELETE_USER_PERMISSIONS = load_query("permissions/delete_user_permissions.sql")

INSERT_SEND_MESSAGE_TASK = load_query("queue/insert_send_message_task.sql")
UPDATE_SEND_TASK_TO_GET_MESSAGE = load_query("queue/update_send_task_to_get_message.sql")
SELECT_NEXT_TASK_WITH_LOCK = load_query("queue/select_next_task_with_lock.sql")
UPDATE_LOCKED_TASK = load_query("queue/update_locked_task.sql")
UPDATE_TASK_COMPLETE = load_query("queue/update_task_complete.sql")
UPDATE_TASK_FAIL = load_query("queue/update_task_fail.sql")
UPDATE_TASK_RETRY = load_query("queue/update_task_retry.sql")
UPDATE_TASK_RESCHEDULE = load_query("queue/update_task_reschedule.sql")
SELECT_RATE_LIMIT = load_query("queue/select_rate_limit.sql")
UPDATE_RATE_LIMIT = load_query("queue/update_rate_limit.sql")

INSERT_SOAP_LOG_RECORD = load_query("audit/insert_soap_log_record.sql")
SELECT_SOAP_LOG_BY_USER = load_query("audit/select_soap_log_by_user.sql")


def blob_text(value: object | None) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        return value
    if isinstance(value, bytes):
        return value.decode("utf-8")
    reader = getattr(value, "read", None)
    if callable(reader):
        content = reader()
        if isinstance(content, bytes):
            return content.decode("utf-8")
        return str(content)
    return str(value)


class FirebirdDatabase:
    def connect(self, *, admin: bool = False) -> Connection:
        settings = get_settings()
        return connect(
            get_dsn(settings),
            user=(
                settings.database_admin_user_name
                if admin
                else settings.database_app_user_name
            ),
            password=(
                settings.database_admin_user_pass
                if admin
                else settings.database_app_user_pass
            ),
            charset=settings.database_charset,
        )

    def bootstrap(self) -> None:
        bootstrap()

    def migrate(self) -> None:
        migrate()

    def bind_user(
        self,
        *,
        full_name: str,
        requested_inn: str,
        phone: str,
        permissions: Sequence[str],
    ) -> None:
        with self.connect() as conn:
            cur = conn.cursor()
            try:
                cur.execute(INSERT_USER, (full_name, requested_inn, phone))
                user_id = cur.fetchone()[0]
                for code in permissions:
                    cur.execute(INSERT_USER_PERMISSION, (user_id, str(code)))
                    if cur.rowcount != 1:
                        raise ValueError(f"Unknown permission: {code!r}")
                cur.execute(INSERT_SEND_MESSAGE_TASK, (user_id, f"SEND_MESSAGE:{user_id}", get_settings().soap_retry))
                conn.commit()
            except DatabaseError as exc:
                conn.rollback()
                if getattr(exc, "sqlcode", None) == UNIQUE_VIOLATION_SQLCODE:
                    raise UserAlreadyBoundError(requested_inn) from exc
                raise

    def get_user(self, inn: str) -> User:
        with self.connect() as conn:
            cur = conn.cursor()
            cur.execute(SELECT_USER_BY_INN, (inn, inn, inn))
            row = cur.fetchone()
            if row is None:
                raise UserNotFoundError(inn)
            user_id, user_inn, full_name, phone, status = row
            cur.execute(SELECT_USER_PERMISSIONS, (user_id,))
            permissions = tuple(Permission(code) for (code,) in cur.fetchall())
        return User(
            inn=user_inn,
            full_name=full_name,
            phone=phone,
            status=ConnectionStatus(status),
            permissions=permissions,
        )

    def get_bind_data(self, user_id: int) -> BindData:
        with self.connect() as conn:
            cur = conn.cursor()
            cur.execute(SELECT_USER_PHONE, (user_id,))
            user_row = cur.fetchone()
            if user_row is None:
                raise UserNotFoundError(str(user_id))
            cur.execute(SELECT_USER_PERMISSIONS, (user_id,))
            permissions = tuple(Permission(code) for (code,) in cur.fetchall())
            return BindData(phone=user_row[0], permissions=permissions)

    def start_user_binding(self, user_id: int, message_id: str) -> None:
        # Сохраняем MessageId и переход задания одной транзакцией.
        # После фиксации транзакции восстановленный воркер продолжит опрос,
        # не отправляя повторную заявку на привязку.
        with self.connect() as conn:
            cur = conn.cursor()
            cur.execute(UPDATE_USER_BINDING_STARTED, (message_id, user_id))
            if cur.rowcount != 1:
                conn.rollback()
                raise RuntimeError(f"Could not update binding state for user {user_id}")
            cur.execute(UPDATE_SEND_TASK_TO_GET_MESSAGE, (message_id, user_id))
            if cur.rowcount != 1:
                conn.rollback()
                raise RuntimeError(f"Could not persist SOAP message id for user {user_id}")
            conn.commit()

    def complete_user(
        self,
        user_id: int,
        inn: str,
        permissions: Sequence[str],
    ) -> None:
        with self.connect() as conn:
            cur = conn.cursor()
            cur.execute(UPDATE_USER_COMPLETE_AND_INN, (inn, user_id))
            if cur.rowcount != 1:
                conn.rollback()
                raise UserNotFoundError(str(user_id))
            cur.execute(DELETE_USER_PERMISSIONS, (user_id,))
            for code in permissions:
                cur.execute(INSERT_USER_PERMISSION, (user_id, code))
                if cur.rowcount != 1:
                    conn.rollback()
                    raise ValueError(f"Unknown permission returned by FNS: {code!r}")
            conn.commit()

    def fail_user(self, user_id: int, error: str) -> None:
        with self.connect() as conn:
            cur = conn.cursor()
            cur.execute(UPDATE_USER_FAIL, (error, user_id))
            conn.commit()

    def claim_task(
        self,
        worker_id: str,
        lease_seconds: float,
    ) -> QueueTask | None:
        with self.connect() as conn:
            cur = conn.cursor()
            cur.execute(SELECT_NEXT_TASK_WITH_LOCK)
            row = cur.fetchone()
            if row is None:
                conn.commit()
                return None
            task_id, user_id, task_type, attempts, max_attempts, message_id = row
            cur.execute(UPDATE_LOCKED_TASK, (worker_id, int(lease_seconds), task_id))
            conn.commit()
        return QueueTask(
            id=task_id,
            user_id=user_id,
            task_type=TaskType(task_type),
            attempt_count=attempts,
            max_attempts=max_attempts,
            fns_message_id=message_id,
        )

    def reserve_global_slot(self, interval_seconds: float) -> float:
        interval_ms = max(1, int(interval_seconds * 1000))
        with self.connect() as conn:
            cur = conn.cursor()
            cur.execute(SELECT_RATE_LIMIT)
            row = cur.fetchone()
            if row is None:
                raise RuntimeError("Global SOAP rate limiter is not initialized")
            wait_ms = max(0, int(row[0] or 0))
            cur.execute(UPDATE_RATE_LIMIT, (interval_ms,))
            conn.commit()
        return wait_ms / 1000

    def complete_task(self, task_id: int) -> None:
        self.update_task(UPDATE_TASK_COMPLETE, (task_id,))

    def fail_task(self, task_id: int, error: str) -> None:
        self.update_task(UPDATE_TASK_FAIL, (error, task_id))

    def retry_task(
        self,
        task_id: int,
        *,
        delay_seconds: float,
        error: str,
    ) -> None:
        self.update_task(UPDATE_TASK_RETRY, (int(delay_seconds), error, task_id))

    def reschedule_task(
        self,
        task_id: int,
        *,
        task_type: TaskType,
        fns_message_id: str | None,
        delay_seconds: float,
    ) -> None:
        with self.connect() as conn:
            cur = conn.cursor()
            cur.execute(UPDATE_TASK_RESCHEDULE, (task_type.value, fns_message_id, int(delay_seconds), task_id))
            conn.commit()

    def update_task(self, sql: str, params: tuple[Any, ...]) -> None:
        with self.connect() as conn:
            cur = conn.cursor()
            cur.execute(sql, params)
            conn.commit()

    def write_audit(self, record: AuditRecord) -> None:
        with self.connect() as conn:
            cur = conn.cursor()
            cur.execute(
                INSERT_SOAP_LOG_RECORD,
                (
                    record.direction.value,
                    record.method_name,
                    record.payload,
                    record.related_user_id,
                    record.related_message_id,
                    record.http_status,
                    record.soap_status,
                    record.error_text,
                    record.correlation_id,
                    record.endpoint,
                    record.duration_ms,
                    record.attempt_no,
                ),
            )
            conn.commit()

    def get_user_history(self, inn: str) -> UserHistory:
        with self.connect() as conn:
            cur = conn.cursor()
            cur.execute(SELECT_SOAP_LOG_BY_USER, (inn, inn))
            rows = cur.fetchall()

        items = [
            AuditRecord(
                created_at=row[0],
                direction=Direction(row[1]),
                method_name=row[2],
                related_message_id=row[3],
                http_status=row[4],
                soap_status=row[5],
                error_text=blob_text(row[6]),
                payload=blob_text(row[7]),
                correlation_id=row[8] or "",
                endpoint=row[9] or "",
                duration_ms=row[10],
                attempt_no=row[11],
            )
            for row in rows
        ]
        if not items:
            # Проверяем пользователя отдельно, чтобы отличить пустую историю от отсутствующего ИНН
            self.get_user(inn)
        return UserHistory(inn=inn, items=items)
