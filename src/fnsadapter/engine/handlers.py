import asyncio
from collections.abc import Awaitable, Callable

from fnsadapter.database.protocol import get_database
from fnsadapter.domain.entities import NextStep, QueueTask, TaskType
from fnsadapter.domain.exceptions import PermanentError
from fnsadapter.soap import client as soap_client

Handler = Callable[[QueueTask], Awaitable[NextStep | None]]


MESSAGE_COMPLETED = "COMPLETED"
MESSAGE_FAILED = "FAILED"

BIND_COMPLETED = "COMPLETED"
BIND_FAILED = "FAILED"
BIND_IN_PROGRESS = "IN_PROGRESS"


def reference(task: QueueTask) -> str:
    if task.fns_message_id is None:
        raise PermanentError(f"Task {task.id} has no FNS reference")
    return task.fns_message_id


async def handle_send_message(task: QueueTask) -> NextStep:
    db = get_database()
    data = await asyncio.to_thread(db.get_bind_data, task.user_id)
    message_id = await soap_client.send_bind_request(
        user_id=task.user_id,
        phone=data.phone,
        permissions=data.permissions,
    )
    await asyncio.to_thread(db.start_user_binding, task.user_id, message_id)
    return NextStep(TaskType.GET_MESSAGE, fns_message_id=message_id)


async def handle_get_message(task: QueueTask) -> NextStep | None:
    message_id = reference(task)
    result = await soap_client.get_message(user_id=task.user_id, message_id=message_id)
    if result.status == MESSAGE_COMPLETED:
        if result.application_id is None:
            raise PermanentError(f"Message {message_id} completed without an application Id")
        return NextStep(TaskType.GET_BIND_PARTNER_STATUS, fns_message_id=result.application_id)
    if result.status == MESSAGE_FAILED:
        await asyncio.to_thread(get_database().fail_user, task.user_id, f"Message {message_id} was not processed")
        return None
    return NextStep(TaskType.GET_MESSAGE, fns_message_id=message_id)


async def handle_get_bind_status(task: QueueTask) -> NextStep | None:
    application_id = reference(task)
    status = await soap_client.get_bind_status(user_id=task.user_id, application_id=application_id)
    if status.result == BIND_COMPLETED:
        if not status.inn:
            raise PermanentError(f"Application {application_id} completed without an INN")
        await asyncio.to_thread(
            get_database().complete_user,
            task.user_id,
            status.inn,
            status.permissions,
        )
        return None
    if status.result == BIND_FAILED:
        await asyncio.to_thread(
            get_database().fail_user,
            task.user_id,
            f"Application {application_id} was rejected",
        )
        return None
    if status.result == BIND_IN_PROGRESS:
        return NextStep(TaskType.GET_BIND_PARTNER_STATUS, fns_message_id=application_id)
    raise PermanentError(f"Unexpected bind status {status.result!r}")


HANDLERS: dict[TaskType, Handler] = {
    TaskType.SEND_MESSAGE: handle_send_message,
    TaskType.GET_MESSAGE: handle_get_message,
    TaskType.GET_BIND_PARTNER_STATUS: handle_get_bind_status,
}
