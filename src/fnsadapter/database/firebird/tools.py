from functools import cache
from pathlib import Path
from posixpath import join as posix_join

from fnsadapter.core.config import Settings


def database_path(settings: Settings) -> str:
    return posix_join(settings.firebird_data_dir, settings.database_name)


def get_dsn(settings: Settings) -> str:
    return (
        f"{settings.database_host}/"
        f"{settings.database_port}:"
        f"{settings.database_name}"
    )


SQL_DIR = Path(__file__).parent / "sql"


@cache
def load_query(name: str) -> str:
    relative_path = Path(name)
    if relative_path.is_absolute():
        raise ValueError(f"SQL query path must be relative: {name!r}")
    path = (SQL_DIR / relative_path).resolve()
    if not path.is_relative_to(SQL_DIR):
        raise ValueError(f"SQL query path escapes SQL directory: {name!r}")
    if not path.is_file():
        raise FileNotFoundError(f"SQL query not found: {name!r}")
    return path.read_text(encoding="utf-8")
