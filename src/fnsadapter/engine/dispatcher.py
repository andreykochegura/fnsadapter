import asyncio
import logging
import os
import socket
from collections.abc import Sequence

from fnsadapter.core.config import Settings, get_settings
from fnsadapter.database.protocol import Database, get_database
from fnsadapter.domain.entities import (
    Permission,
    QueueTask,
    TaskType,
    User,
    UserHistory,
)
from fnsadapter.domain.exceptions import PermanentError
from fnsadapter.engine.handlers import HANDLERS


async def bind_user(
    *,
    full_name: str,
    inn: str,
    phone: str,
    permissions: Sequence[Permission],
) -> None:
    await asyncio.to_thread(
        get_database().bind_user,
        full_name=full_name,
        requested_inn=inn,
        phone=phone,
        permissions=permissions,
    )


async def get_user(inn: str) -> User:
    return await asyncio.to_thread(
        get_database().get_user,
        inn,
    )


async def get_history(inn: str) -> UserHistory:
    return await asyncio.to_thread(
        get_database().get_user_history,
        inn,
    )


logger = logging.getLogger(__name__)

STATUS_INTERVAL = 3600 / 5 + 1

GLOBALLY_LIMITED = {TaskType.GET_MESSAGE, TaskType.GET_BIND_PARTNER_STATUS}


def min_interval(task_type: TaskType, settings: Settings) -> float:
    if task_type is TaskType.GET_MESSAGE:
        return settings.global_interval
    if task_type is TaskType.GET_BIND_PARTNER_STATUS:
        return STATUS_INTERVAL
    return 0.0


async def dispatch() -> None:
    settings = get_settings()
    db = get_database()
    worker_id = f"{socket.gethostname()}:{os.getpid()}"
    while True:
        try:
            task = await asyncio.to_thread(db.claim_task, worker_id, settings.lease_seconds)
            if task is None:
                await asyncio.sleep(settings.idle_sleep)
                continue
            if task.task_type in GLOBALLY_LIMITED:
                wait = await asyncio.to_thread(db.reserve_global_slot, settings.global_interval)
                if wait > settings.lease_seconds / 2:
                    await asyncio.to_thread(
                        db.reschedule_task,
                        task.id,
                        task_type=task.task_type,
                        fns_message_id=task.fns_message_id,
                        delay_seconds=wait,
                    )
                    continue
                if wait > 0:
                    await asyncio.sleep(wait)
            await run(db, task, settings)
        except Exception:
            logger.exception("Dispatcher iteration failed")
            await asyncio.sleep(settings.error_sleep)


async def run(db: Database, task: QueueTask, settings: Settings) -> None:
    handler = HANDLERS.get(task.task_type)
    if handler is None:
        await asyncio.to_thread(db.fail_task, task.id, f"No handler for {task.task_type!r}")
        return
    try:
        step = await handler(task)
    except PermanentError as exc:
        logger.error("Task %s failed permanently: %r", task.id, exc)
        await asyncio.to_thread(db.fail_task, task.id, repr(exc))
        await asyncio.to_thread(db.fail_user, task.user_id, repr(exc))
        return
    except Exception as exc:
        await retry(db, task, exc, settings)
        return
    if step is None:
        await asyncio.to_thread(db.complete_task, task.id)
        return
    delay = step.delay_seconds
    if step.task_type == task.task_type:
        delay = max(delay, min_interval(task.task_type, settings))
    await asyncio.to_thread(
        db.reschedule_task,
        task.id,
        task_type=step.task_type,
        fns_message_id=step.fns_message_id,
        delay_seconds=delay,
    )


async def retry(db: Database, task: QueueTask, exc: Exception, settings: Settings) -> None:
    attempt = task.attempt_count + 1
    if attempt >= task.max_attempts:
        logger.error("Task %s exhausted %s attempts: %r", task.id, attempt, exc)
        error = f"Max attempts exceeded: {exc!r}"
        await asyncio.to_thread(db.fail_task, task.id, error)
        await asyncio.to_thread(db.fail_user, task.user_id, error)
        return
    delay = max(
        min(settings.backoff_base * 2 ** (attempt - 1), settings.backoff_max),
        min_interval(task.task_type, settings),
    )
    logger.warning("Task %s attempt %s failed, retry in %.0f s", task.id, attempt, delay, exc_info=exc)
    await asyncio.to_thread(db.retry_task, task.id, delay_seconds=delay, error=repr(exc))
