from collections.abc import Sequence
from xml.sax.saxutils import escape

SOAP_ENV_NS = "http://schemas.xmlsoap.org/soap/envelope/"
ASYNC_NS = "urn://x-artefacts-gnivcru/inplat/servin/OpenApiAsyncMessageConsumerService/types/1.0"
SMZ_NS = "urn://x-artefacts-gnivcru/ais3/SMZ/SmzPartnersIntegrationService/types/1.0"


def _envelope(body: str) -> str:
    return (
        f'<s:Envelope xmlns:s="{SOAP_ENV_NS}" xmlns:a="{ASYNC_NS}" xmlns:f="{SMZ_NS}">'
        f"<s:Body>{body}</s:Body>"
        "</s:Envelope>"
    )


def build_send_bind_request(phone: str, permissions: Sequence[str]) -> str:
    items = "".join(f"<f:Permissions>{escape(p)}</f:Permissions>" for p in permissions)
    return _envelope(
        "<a:SendMessageRequest><a:Message>"
        "<f:PostBindPartnerWithPhoneRequest>"
        f"<f:Phone>+{escape(phone)}</f:Phone>"
        f"{items}"
        "</f:PostBindPartnerWithPhoneRequest>"
        "</a:Message></a:SendMessageRequest>"
    )


def build_get_message_request(message_id: str) -> str:
    return _envelope(f"<a:GetMessageRequest><a:MessageId>{escape(message_id)}</a:MessageId></a:GetMessageRequest>")


def build_get_bind_status_request(application_id: str) -> str:
    return _envelope(
        f"<f:GetBindPartnerStatusRequest><f:Id>{escape(application_id)}</f:Id></f:GetBindPartnerStatusRequest>"
    )
