import asyncio
import time
import uuid
from collections.abc import Callable, Sequence
from dataclasses import replace
from datetime import datetime

import httpx

from fnsadapter.core.config import get_settings
from fnsadapter.database.protocol import Database, get_database
from fnsadapter.domain.entities import AuditRecord, Direction
from fnsadapter.domain.exceptions import PermanentError
from fnsadapter.soap import builders, parsers
from fnsadapter.soap.models import BindStatus, MessageResult, SoapParseError

HEADERS = {"Content-Type": "text/xml; charset=utf-8", "SOAPAction": '""'}


def http_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=get_settings().soap_timeout)


def elapsed_ms(started: float) -> int:
    return int((time.perf_counter() - started) * 1000)


def no_reference(_: object) -> None:
    return None


async def _audit_incoming(db: Database, record: AuditRecord) -> None:
    # Не теряем запись аудита молча: при ошибке очередь повторит операцию.
    await asyncio.to_thread(db.write_audit, record)


async def call[T](
    *,
    method_name: str,
    body: str,
    user_id: int,
    related_message_id: str | None,
    parse: Callable[[str], T],
    reference: Callable[[T], str | None] = no_reference,
) -> T:
    settings = get_settings()
    db = get_database()

    outgoing = AuditRecord(
        direction=Direction.OUTGOING,
        method_name=method_name,
        payload=body,
        created_at=datetime.now().astimezone(),
        correlation_id=str(uuid.uuid4()),
        endpoint=settings.soap_url,
        related_user_id=user_id,
        related_message_id=related_message_id,
    )
    await asyncio.to_thread(db.write_audit, outgoing)
    started = time.perf_counter()
    try:
        async with http_client() as http:
            response = await http.post(settings.soap_url, content=body.encode("utf-8"), headers=HEADERS)
    except httpx.HTTPError as exc:
        await _audit_incoming(
            db,
            replace(
                outgoing,
                direction=Direction.INCOMING,
                payload="",
                error_text=repr(exc),
                duration_ms=elapsed_ms(started),
            ),
        )
        raise
    text = response.text
    incoming = replace(
        outgoing,
        direction=Direction.INCOMING,
        payload=text,
        http_status=response.status_code,
        duration_ms=elapsed_ms(started),
    )
    fault = parsers.find_fault(text)
    if fault is not None:
        await _audit_incoming(db, replace(incoming, soap_status=fault.code, error_text=fault.message))
        if fault.permanent:
            raise PermanentError(str(fault)) from fault
        raise fault
    if response.is_error:
        await _audit_incoming(db, replace(incoming, error_text=f"HTTP {response.status_code}"))
        response.raise_for_status()
    try:
        result = parse(text)
    except SoapParseError as exc:
        await _audit_incoming(db, replace(incoming, error_text=str(exc)))
        raise
    await _audit_incoming(
        db,
        replace(
            incoming,
            soap_status="OK",
            related_message_id=related_message_id or reference(result),
        ),
    )
    return result


async def send_bind_request(*, user_id: int, phone: str, permissions: Sequence[str]) -> str:
    return await call(
        method_name="SendMessageRequest",
        body=builders.build_send_bind_request(phone, permissions),
        user_id=user_id,
        related_message_id=None,
        parse=parsers.parse_send_message_response,
        reference=lambda message_id: message_id,
    )


async def get_message(*, user_id: int, message_id: str) -> MessageResult:
    return await call(
        method_name="GetMessageRequest",
        body=builders.build_get_message_request(message_id),
        user_id=user_id,
        related_message_id=message_id,
        parse=parsers.parse_get_message_response,
    )


async def get_bind_status(*, user_id: int, application_id: str) -> BindStatus:
    return await call(
        method_name="GetBindPartnerStatusRequest",
        body=builders.build_get_bind_status_request(application_id),
        user_id=user_id,
        related_message_id=application_id,
        parse=parsers.parse_get_bind_status_response,
    )
