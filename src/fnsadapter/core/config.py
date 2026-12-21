from functools import lru_cache
from importlib.metadata import PackageNotFoundError, metadata

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

try:
    _metadata = metadata("fnsadapter")
except PackageNotFoundError:
    _metadata = None


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = _metadata["Name"] if _metadata else "fnsadapter"
    app_version: str = _metadata["Version"] if _metadata else "0.1.0"
    app_description: str = _metadata["Summary"] if _metadata else "FNS Adapter"
    is_production: bool = False
    database_engine: str = "firebird"
    database_name: str = "db.fdb"
    database_host: str = "localhost"
    database_port: int = 3050
    database_charset: str = "UTF8"
    database_db_charset: str = "UTF8"
    database_admin_name: str = "SYSDBA"
    database_admin_password: str = "change_me"
    database_app_user: str = "APP"
    database_app_password: str = "change_me"
    database_migrate_user: str = "MIGRATE"
    database_migrate_password: str = "change_me"
    firebird_data_dir: str = "/var/lib/firebird/data"
    uvicorn_workers_num: int = 1
    idle_sleep: float = Field(default=1, gt=0)
    error_sleep: float = Field(default=5, gt=0)
    lease_seconds: float = Field(default=120, gt=0)
    backoff_base: float = Field(default=5, gt=0)
    backoff_max: float = Field(default=300, gt=0)
    global_interval: float = Field(default=5, gt=0)
    soap_url: str = ""
    soap_timeout: float = Field(default=10, gt=0)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
