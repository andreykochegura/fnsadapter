from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class MessageResult:
    status: str
    application_id: str | None


@dataclass(frozen=True, slots=True)
class BindStatus:
    result: str
    inn: str | None
    permissions: tuple[str, ...]


class SoapParseError(Exception):
    pass


class SoapFault(Exception):
    def __init__(self, code: str, message: str, *, permanent: bool) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message
        self.permanent = permanent
