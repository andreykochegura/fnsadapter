import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from string import Template

from firebird.driver import connect

from fnsadapter.core.config import Settings, get_settings
from fnsadapter.database.firebird.tools import get_dsn, load_query

SELECT_TABLE_EXISTS = load_query("system/select_table_exists.sql")


INITIALIZATION_RELATION = "MIGRATIONS"


def bootstrap() -> None:
    settings = get_settings()
    dsn = get_dsn(settings)

    # Firebird-контейнер создаёт файл БД при первом запуске; bootstrap работает с уже доступной БД.
    with connect(
        dsn,
        user=settings.database_admin_user_name,
        password=settings.database_admin_user_pass,
        charset=settings.database_charset,
    ) as conn:
        cursor = conn.cursor()
        cursor.execute(SELECT_TABLE_EXISTS, (INITIALIZATION_RELATION,))
        if cursor.fetchone() is not None:
            return

    execute_bootstrap_sql(settings)


def execute_bootstrap_sql(settings: Settings) -> None:
    dsn = get_dsn(settings)
    tpl_path = Path(__file__).parent / "bootstrap.tpl.sql"
    tpl = tpl_path.read_text(encoding="utf-8")

    sql = Template(tpl).substitute(
        database_app_user_name=settings.database_app_user_name,
        database_app_user_pass=settings.database_app_user_pass,
        database_migrate_user_name=settings.database_migrate_user_name,
        database_migrate_user_pass=settings.database_migrate_user_pass,
    )

    isql = shutil.which("isql") or shutil.which("isql-fb")
    if isql is None:
        raise RuntimeError(
            "Firebird isql client is required (install firebird3.0-utils)"
        )

    env = os.environ.copy()
    env.update(
        {
            "ISC_USER": settings.database_admin_user_name,
            "ISC_PASSWORD": settings.database_admin_user_pass,
        }
    )

    with tempfile.TemporaryDirectory(prefix="firebird-bootstrap-") as temp_dir:
        script_path = Path(temp_dir) / "bootstrap.isql"
        script_path.write_text(sql, encoding="utf-8")

        result = subprocess.run(
            [isql, "-b", "-q", "-ch", settings.database_charset, "-i", str(script_path), dsn],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )

    if result.returncode != 0:
        output = f"{result.stdout}\n{result.stderr}"
        for secret in (
            settings.database_admin_user_pass,
            settings.database_app_user_pass,
            settings.database_migrate_user_pass,
        ):
            if secret:
                output = output.replace(secret, "***")
        raise RuntimeError(f"Bootstrap failed:\n{output}")
