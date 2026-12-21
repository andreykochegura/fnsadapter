from collections.abc import Sequence

from firebird.driver import DatabaseError, connect

from fnsadapter.core.config import get_settings
from fnsadapter.database.firebird.bootstrap.runner import bootstrap
from fnsadapter.database.firebird.migrate.runner import migrate
from fnsadapter.database.firebird.tools import get_dsn
from fnsadapter.domain.entities import AuditRecord, BindData, ConnectionStatus, Permission, QueueTask, TaskType, User
from fnsadapter.domain.exceptions import UserAlreadyBoundError, UserNotFoundError

UNIQUE_VIOLATION_SQLCODE = -803


class FirebirdDatabase:
    def _connect(self, *, admin: bool = False):
        settings = get_settings()
        return connect(
            get_dsn(settings),
            user=settings.database_admin_name if admin else settings.database_app_user,
            password=settings.database_admin_password if admin else settings.database_app_password,
            charset=settings.database_charset,
        )

    def bootstrap(self) -> None:
        bootstrap()

    def migrate(self) -> None:
        migrate()

    def bind_user(self, *, full_name: str, requested_inn: str, phone: str, permissions: Sequence[str]) -> None:
        with self._connect() as conn:
            cur = conn.cursor()
            try:
                cur.execute(
                    "INSERT INTO users (full_name, requested_inn, phone, connection_status) VALUES (?, ?, ?, 'PENDING') RETURNING id",
                    (full_name, requested_inn, phone),
                )
                user_id = cur.fetchone()[0]
                for code in permissions:
                    cur.execute(
                        "INSERT INTO user_partner_permissions (user_id, permission_id) SELECT ?, id FROM partner_permissions WHERE code = ?",
                        (user_id, str(code)),
                    )
                    if cur.rowcount != 1:
                        raise ValueError(f"Unknown permission: {code!r}")
                cur.execute(
                    "INSERT INTO request_queue (user_id, task_type, status, run_at, dedup_key) VALUES (?, 'SEND_MESSAGE', 'PENDING', CURRENT_TIMESTAMP, ?)",
                    (user_id, f"SEND_MESSAGE:{user_id}"),
                )
                conn.commit()
            except DatabaseError as exc:
                conn.rollback()
                if getattr(exc, "sqlcode", None) == UNIQUE_VIOLATION_SQLCODE:
                    raise UserAlreadyBoundError(requested_inn) from exc
                raise

    def get_user(self, inn: str) -> User:
        with self._connect() as conn:
            cur = conn.cursor()
            cur.execute(
                "SELECT id, COALESCE(fns_inn, requested_inn), full_name, phone, connection_status FROM users WHERE requested_inn = ? OR fns_inn = ? ORDER BY CASE WHEN fns_inn = ? THEN 0 ELSE 1 END ROWS 1",
                (inn, inn, inn),
            )
            row = cur.fetchone()
            if row is None:
                raise UserNotFoundError(inn)
            user_id, user_inn, full_name, phone, status = row
            cur.execute(
                "SELECT p.code FROM user_partner_permissions upp JOIN partner_permissions p ON p.id = upp.permission_id WHERE upp.user_id = ? ORDER BY p.code",
                (user_id,),
            )
            permissions = tuple(Permission(code) for (code,) in cur.fetchall())
        return User(
            inn=user_inn, full_name=full_name, phone=phone, status=ConnectionStatus(status), permissions=permissions
        )

    def get_bind_data(self, user_id: int) -> BindData:
        with self._connect() as conn:
            cur = conn.cursor()
            cur.execute("SELECT phone FROM users WHERE id = ?", (user_id,))
            row = cur.fetchone()
            if row is None:
                raise UserNotFoundError(str(user_id))
            cur.execute(
                "SELECT p.code FROM user_partner_permissions upp JOIN partner_permissions p ON p.id=upp.permission_id WHERE upp.user_id=? ORDER BY p.code",
                (user_id,),
            )
            return BindData(phone=row[0], permissions=tuple(Permission(r[0]) for r in cur.fetchall()))

    def start_user_binding(self, user_id: int, message_id: str) -> None:
        # Persist the remote MessageId and task transition atomically. If the
        # worker dies after this commit, the lease recovery resumes polling
        # instead of submitting a duplicate bind request.
        with self._connect() as conn:
            cur = conn.cursor()
            cur.execute(
                "UPDATE users SET fns_message_id=?, connection_status='IN_PROGRESS' WHERE id=?",
                (message_id, user_id),
            )
            cur.execute(
                "UPDATE request_queue SET task_type='GET_MESSAGE', fns_message_id=? "
                "WHERE user_id=? AND task_type='SEND_MESSAGE' AND status='RUNNING'",
                (message_id, user_id),
            )
            if cur.rowcount != 1:
                conn.rollback()
                raise RuntimeError(f"Could not persist SOAP message id for user {user_id}")
            conn.commit()

    def complete_user(self, user_id: int, inn: str, permissions: Sequence[str]) -> None:
        with self._connect() as conn:
            cur = conn.cursor()
            cur.execute(
                "UPDATE users SET fns_inn=?, connection_status='COMPLETED', last_error=NULL WHERE id=?", (inn, user_id)
            )
            cur.execute("DELETE FROM user_partner_permissions WHERE user_id=?", (user_id,))
            for code in permissions:
                cur.execute(
                    "INSERT INTO user_partner_permissions (user_id, permission_id) SELECT ?, id FROM partner_permissions WHERE code=?",
                    (user_id, code),
                )
            conn.commit()

    def fail_user(self, user_id: int, error: str) -> None:
        with self._connect() as conn:
            cur = conn.cursor()
            cur.execute("UPDATE users SET connection_status='FAILED', last_error=? WHERE id=?", (error, user_id))
            conn.commit()

    def claim_task(self, worker_id: str, lease_seconds: float) -> QueueTask | None:
        with self._connect() as conn:
            cur = conn.cursor()
            cur.execute(
                "SELECT FIRST 1 id, user_id, task_type, attempt_count, max_attempts, fns_message_id FROM request_queue WHERE (status='PENDING' AND run_at <= CURRENT_TIMESTAMP) OR (status='RUNNING' AND locked_until < CURRENT_TIMESTAMP) ORDER BY run_at, id WITH LOCK SKIP LOCKED"
            )
            row = cur.fetchone()
            if row is None:
                conn.commit()
                return None
            task_id, user_id, task_type, attempts, max_attempts, message_id = row
            cur.execute(
                "UPDATE request_queue SET status='RUNNING', locked_by=?, locked_until=DATEADD(SECOND, ?, CURRENT_TIMESTAMP), attempt_count=attempt_count+1 WHERE id=?",
                (worker_id, int(lease_seconds), task_id),
            )
            conn.commit()
        return QueueTask(
            id=task_id,
            user_id=user_id,
            task_type=TaskType(task_type),
            attempt_count=attempts,
            max_attempts=max_attempts,
            fns_message_id=message_id,
        )

    def complete_task(self, task_id: int) -> None:
        self._update_task("UPDATE request_queue SET status='DONE' WHERE id=?", (task_id,))

    def fail_task(self, task_id: int, error: str) -> None:
        self._update_task("UPDATE request_queue SET status='FAILED', last_error=? WHERE id=?", (error, task_id))

    def retry_task(self, task_id: int, *, delay_seconds: float, error: str) -> None:
        self._update_task(
            "UPDATE request_queue SET status='PENDING', run_at=DATEADD(SECOND, ?, CURRENT_TIMESTAMP), last_error=?, locked_by=NULL, locked_until=NULL WHERE id=?",
            (int(delay_seconds), error, task_id),
        )

    def reschedule_task(
        self, task_id: int, *, task_type: TaskType, fns_message_id: str | None, delay_seconds: float
    ) -> None:
        with self._connect() as conn:
            cur = conn.cursor()
            cur.execute(
                "UPDATE request_queue SET task_type=?, fns_message_id=?, status='PENDING', run_at=DATEADD(SECOND, ?, CURRENT_TIMESTAMP), locked_by=NULL, locked_until=NULL WHERE id=?",
                (task_type.value, fns_message_id, int(delay_seconds), task_id),
            )
            conn.commit()

    def _update_task(self, sql: str, params: tuple) -> None:
        with self._connect() as conn:
            cur = conn.cursor()
            cur.execute(sql, params)
            conn.commit()

    def write_audit(self, record: AuditRecord) -> None:
        with self._connect() as conn:
            cur = conn.cursor()
            cur.execute(
                "INSERT INTO integration_audit_log (direction, method_name, payload, related_user_id, related_message_id, http_status, soap_status, error_text, correlation_id, endpoint, duration_ms, attempt_no) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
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
