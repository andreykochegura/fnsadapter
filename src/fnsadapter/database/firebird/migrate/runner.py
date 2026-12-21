import os
import shutil
import subprocess
import time
from hashlib import sha256
from pathlib import Path

from firebird.driver import connect

from fnsadapter.core.config import get_settings
from fnsadapter.database.firebird.tools import get_dsn


def migrate() -> None:
    settings = get_settings()
    dsn = get_dsn(settings)
    versions = Path(__file__).parent / "versions"
    env = {**os.environ, "ISC_USER": settings.database_migrate_user, "ISC_PASSWORD": settings.database_migrate_password}

    with connect(
        dsn,
        user=settings.database_migrate_user,
        password=settings.database_migrate_password,
        charset=settings.database_charset,
    ) as conn:
        cur = conn.cursor()
        cur.execute("SELECT file_name, checksum FROM migrations")
        applied = dict(cur.fetchall())
        for path in sorted(versions.glob("*.isql")):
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
                raise RuntimeError(f"Migration {path.name!r} failed:\n{result.stdout}\n{result.stderr}")
            cur.execute(
                "INSERT INTO migrations (file_name, checksum, applied_by, status, execution_ms) VALUES (?, ?, CURRENT_USER, 'applied', ?)",
                (path.name, checksum, int((time.perf_counter() - started) * 1000)),
            )
            conn.commit()
