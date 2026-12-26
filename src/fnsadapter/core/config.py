from collections.abc import Mapping
from functools import lru_cache
from importlib.metadata import PackageNotFoundError, metadata
from typing import cast

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings

METADATA: Mapping[str, str]
try:
    METADATA = cast("Mapping[str, str]", metadata("fnsadapter"))
except PackageNotFoundError:
    METADATA = {"Name": "fnsadapter", "Version": "0.1.0", "Summary": "REST API adapter for FNS SOAP integration"}


class Settings(BaseSettings):
    app_name: str = METADATA["Name"]
    app_version: str = METADATA["Version"]
    app_description: str = METADATA["Summary"]

    is_production: bool = Field(...)
    log_level: str = Field(...)

    database_engine: str = Field(...)
    database_name: str = Field(...)
    firebird_data_dir: str = Field(...)
    database_host: str = Field(...)
    database_port: int = Field(...)
    database_charset: str = Field(...)
    database_admin_user_name: str = Field(...)
    database_admin_user_pass: str = Field(...)
    database_app_user_name: str = Field(...)
    database_app_user_pass: str = Field(...)
    database_migrate_user_name: str = Field(...)
    database_migrate_user_pass: str = Field(...)

    idle_sleep: float = Field(..., gt=0)
    error_sleep: float = Field(..., gt=0)
    lease_seconds: float = Field(..., gt=0)
    backoff_base: float = Field(..., gt=0)
    backoff_max: float = Field(..., gt=0)
    global_interval: float = Field(..., gt=0)

    soap_timeout: float = Field(..., gt=0)
    soap_retry: int = Field(..., gt=0)
    soap_url: str = Field(..., min_length=1)

    @field_validator("database_name")
    @classmethod
    def validate_database_name(cls, value: str) -> str:
        value = value.strip()
        if not value or "/" in value or "\\" in value or value in {".", ".."}:
            raise ValueError("DATABASE_NAME must be a file name inside FIREBIRD_DATA_DIR")
        return value

    @field_validator("firebird_data_dir")
    @classmethod
    def validate_firebird_data_dir(cls, value: str) -> str:
        value = value.strip()
        if not value.startswith("/") or not value.endswith("/"):
            raise ValueError("FIREBIRD_DATA_DIR must be an absolute POSIX path ending with '/'")
        return value

    @field_validator("soap_url")
    @classmethod
    def validate_soap_url(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("SOAP_URL must not be empty")
        from urllib.parse import urlsplit

        parsed = urlsplit(value)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError("SOAP_URL must be a valid HTTP or HTTPS URL")
        return value.rstrip("/")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
