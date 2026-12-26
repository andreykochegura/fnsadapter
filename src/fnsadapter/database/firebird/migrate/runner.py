import os
import shutil
import subprocess
import time
from hashlib import sha256
from pathlib import Path

from firebird.driver import connect

from fnsadapter.core.config import get_settings
from fnsadapter.database.firebird.tools import get_dsn, load_query

SELECT_MIGRATIONS = load_query("migrate/select_migrations.sql")
INSERT_MIGRATION = load_query("migrate/insert_migration.sql")


def migrate() -> None:
    settings = get_settings()
    dsn = get_dsn(settings)
    versions = Path(__file__).parent / "versions"
    env = {
        **os.environ,
        "ISC_USER": settings.database_migrate_user_name,
        "ISC_PASSWORD": settings.database_migrate_user_pass,
    }
    with connect(
        dsn,
        user=settings.database_migrate_user_name,
        password=settings.database_migrate_user_pass,
        charset=settings.database_charset,
    ) as conn:
        cur = conn.cursor()
        cur.execute(SELECT_MIGRATIONS)
        applied = dict(cur.fetchall())
        for path in sorted(versions.glob("*.sql")):
            checksum = sha256(path.read_bytes()).hexdigest()
            if path.name in applied:
                if applied[path.name].strip() != checksum:
                    raise RuntimeError(f"Migration {path.name!r} was modified after it was applied")
                continue
            started = time.perf_counter()
            isql = shutil.which("isql") or shutil.which("isql-fb")
            if isql is None:
                raise RuntimeError("Firebird isql client is required (install firebird3.0-utils)")
            result = subprocess.run(
                [isql, "-b", "-q", "-ch", settings.database_charset, "-i", str(path), dsn],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            if result.returncode:
                output = f"{result.stdout}\n{result.stderr}"
                for secret in (settings.database_admin_user_pass, settings.database_migrate_user_pass):
                    if secret:
                        output = output.replace(secret, "***")
                raise RuntimeError(f"Migration {path.name!r} failed:\n{output}")
            cur.execute(INSERT_MIGRATION, (path.name, checksum, int((time.perf_counter() - started) * 1000)))
            conn.commit()
