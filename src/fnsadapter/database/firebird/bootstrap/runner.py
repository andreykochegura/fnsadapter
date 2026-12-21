import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from string import Template

from firebird.driver import DatabaseError, connect, create_database

from fnsadapter.core.config import get_settings
from fnsadapter.database.firebird.tools import get_dsn


def bootstrap() -> None:
    settings = get_settings()
    dsn = get_dsn(settings)

    # The database container owns the data volume; checking a local file in the
    # application container is incorrect because that volume is not mounted here.
    try:
        with connect(
            dsn,
            user=settings.database_admin_name,
            password=settings.database_admin_password,
            charset=settings.database_charset,
        ) as conn:
            cur = conn.cursor()
            cur.execute("SELECT 1 FROM RDB$RELATIONS WHERE RDB$RELATION_NAME = 'MIGRATIONS'")
            if cur.fetchone() is not None:
                return
    except DatabaseError:
        with create_database(
            dsn,
            user=settings.database_admin_name,
            password=settings.database_admin_password,
            charset=settings.database_charset,
        ):
            pass

    execute_bootstrap_sql(settings)


def execute_bootstrap_sql(settings) -> None:

    template = Template(Path(__file__).with_name("bootstrap.isql.tpl").read_text(encoding="utf-8"))

    sql = template.substitute(
        DATABASE_APP_USER=settings.database_app_user,
        DATABASE_APP_PASSWORD=settings.database_app_password,
        DATABASE_MIGRATE_USER=settings.database_migrate_user,
        DATABASE_MIGRATE_PASSWORD=settings.database_migrate_password,
    )

    env = {
        **os.environ,
        "ISC_USER": settings.database_admin_name,
        "ISC_PASSWORD": settings.database_admin_password,
    }

    isql = shutil.which("isql") or shutil.which("isql-fb")
    if isql is None:
        raise RuntimeError("Firebird isql client is required (install firebird3.0-utils)")

    with tempfile.TemporaryDirectory() as tmp:
        script = Path(tmp) / "bootstrap.isql"
        script.write_text(sql, encoding="utf-8")

        result = subprocess.run(
            [isql, "-b", "-q", "-ch", settings.database_charset, "-i", str(script), get_dsn(settings)],
            env=env,
            capture_output=True,
            text=True,
        )

    if result.returncode != 0:
        output = f"{result.stdout}\n{result.stderr}"
        for secret in (settings.database_app_password, settings.database_migrate_password):
            output = output.replace(secret, "***")
        raise RuntimeError(f"Bootstrap не применён:\n{output}")
