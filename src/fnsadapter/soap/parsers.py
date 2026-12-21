from xml.etree.ElementTree import Element, ParseError

from defusedxml import DefusedXmlException
from defusedxml import ElementTree as DefusedET

from fnsadapter.soap.models import BindStatus, MessageResult, SoapFault, SoapParseError


def _parse(xml: str) -> Element:
    try:
        return DefusedET.fromstring(xml, forbid_dtd=True)
    except (ParseError, DefusedXmlException) as exc:
        raise SoapParseError(f"Malformed XML: {exc}") from exc


def _local(tag: str) -> str:
    return tag.rpartition("}")[2]


def _find(root: Element, name: str) -> Element | None:
    return next((el for el in root.iter() if _local(el.tag) == name), None)


def _find_all(root: Element, name: str) -> list[Element]:
    return [el for el in root.iter() if _local(el.tag) == name]


def _text(root: Element | None, name: str) -> str | None:
    element = _find(root, name) if root is not None else None
    if element is None or element.text is None:
        return None
    return element.text.strip() or None


def parse_send_message_response(xml: str) -> str:
    message_id = _text(_parse(xml), "MessageId")
    if message_id is None:
        raise SoapParseError("SendMessageResponse has no MessageId")
    return message_id


def parse_get_message_response(xml: str) -> MessageResult:
    root = _parse(xml)
    status = _text(root, "ProcessingStatus")
    if status is None:
        raise SoapParseError("GetMessageResponse has no ProcessingStatus")
    return MessageResult(status=status, application_id=_text(_find(root, "Message"), "Id"))


def parse_get_bind_status_response(xml: str) -> BindStatus:
    response = _find(_parse(xml), "GetBindPartnerStatusResponse")
    if response is None:
        raise SoapParseError("No GetBindPartnerStatusResponse in the body")

    result = _text(response, "Result")
    if result is None:
        raise SoapParseError("GetBindPartnerStatusResponse has no Result")

    permissions = tuple(value for el in _find_all(response, "Permissions") if (value := (el.text or "").strip()))
    return BindStatus(result=result, inn=_text(response, "Inn"), permissions=permissions)


def find_fault(xml: str) -> SoapFault | None:
    try:
        root = _parse(xml)
    except SoapParseError:
        return None

    fault = _find(root, "Fault")
    if fault is None:
        return None

    code = _text(fault, "faultcode") or "UNKNOWN"
    message = _text(fault, "faultstring") or ""

    platform_error = _find(fault, "SmzPlatformError")
    if platform_error is not None:
        return SoapFault(
            _text(platform_error, "Code") or code,
            _text(platform_error, "Message") or message,
            permanent=True,
        )

    return SoapFault(code, message, permanent=code.rpartition(":")[2].startswith("Client"))
