from fnsadapter.soap.builders import build_get_message_request, build_send_bind_request
from fnsadapter.soap.parsers import parse_get_message_response, parse_send_message_response


def test_build_send_bind_request_escapes_values() -> None:
    xml = build_send_bind_request("79990000001", ["INCOME_LIST", "TAX_PAYMENT"])
    assert "+79990000001" in xml
    assert "<f:Permissions>INCOME_LIST</f:Permissions>" in xml
    assert "<f:Permissions>TAX_PAYMENT</f:Permissions>" in xml


def test_build_get_message_request() -> None:
    xml = build_get_message_request("id&value")
    assert "id&amp;value" in xml


def test_parse_send_message_response() -> None:
    xml = '''<Envelope><Body><SendMessageResponse><MessageId>abc-123</MessageId></SendMessageResponse></Body></Envelope>'''
    assert parse_send_message_response(xml) == "abc-123"


def test_parse_get_message_response() -> None:
    xml = '''<Envelope><Body><GetMessageResponse><ProcessingStatus>COMPLETED</ProcessingStatus><Message><PostBindPartnerWithPhoneResponse><Id>app-1</Id></PostBindPartnerWithPhoneResponse></Message></GetMessageResponse></Body></Envelope>'''
    result = parse_get_message_response(xml)
    assert result.status == "COMPLETED"
    assert result.application_id == "app-1"
