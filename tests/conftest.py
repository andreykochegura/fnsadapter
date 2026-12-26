import time
from pathlib import Path

import pytest
import respx
from fastapi.testclient import TestClient
from firebird.driver import connect
from freezegun import freeze_time
from httpx import Response
from testcontainers.core.container import DockerContainer
from testcontainers.core.network import Network

from fnsadapter.api.app import create_app
from fnsadapter.core.config import Settings

ROOT = Path(__file__).resolve().parents[1]
ADMIN = "masterkey"
APP_PASSWORD = "app_test_password"
MIGRATE_PASSWORD = "migrate_test_password"
SOAP_URL = "http://soap-emulator.test/soap"


ORDER = {
    "smoke": 0,
    "functional": 1,
    "fuzz_regress": 2,
    "fuzz": 3,
    "load": 4,
    "stress": 5,
    "scalability": 6,
    "mutation": 7,
}


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    items.sort(
        key=lambda item: (
            min((ORDER[m.name] for m in item.iter_markers() if m.name in ORDER), default=99),
            item.nodeid,
        )
    )


def execute_script(connection, source: str, delimiter: str) -> None:
    source = source.replace("SET TERM ^ ;", "").replace("SET TERM ; ^", "")
    for statement in source.split(delimiter):
        statement = statement.strip()
        if statement:
            connection.cursor().execute(statement)
    connection.commit()


@pytest.fixture(scope="session")
def test_network():
    network = Network()
    network.create()
    try:
        yield network
    finally:
        network.remove()


@pytest.fixture(scope="session")
def firebird_container(test_network):
    # Для интеграционных тестов всегда используется отдельный настоящий Firebird.
    container = (
        DockerContainer("firebirdsql/firebird:5")
        .with_network(test_network)
        .with_network_aliases("firebird-db")
        .with_exposed_ports(3050)
        .with_env("FIREBIRD_ROOT_PASSWORD", ADMIN)
        .with_env("FIREBIRD_DATABASE", "fnsadapter_test.fdb")
        .with_env("FIREBIRD_DATABASE_DEFAULT_CHARACTER_SET", "UTF8")
    )
    container.start()
    try:
        yield container
    finally:
        container.stop()


@pytest.fixture(scope="session")
def database_settings(firebird_container) -> Settings:
    host = firebird_container.get_container_host_ip()
    port = int(firebird_container.get_exposed_port(3050))
    values = {
        "is_production": False,
        "log_level": "WARNING",
        "database_engine": "firebird",
        "database_name": "fnsadapter_test.fdb",
        "database_host": host,
        "database_port": port,
        "database_charset": "UTF8",
        "database_admin_user_name": "SYSDBA",
        "database_admin_user_pass": ADMIN,
        "database_app_user_name": "fns_app",
        "database_app_user_pass": APP_PASSWORD,
        "database_migrate_user_name": "fns_migrate",
        "database_migrate_user_pass": MIGRATE_PASSWORD,
        "idle_sleep": 0.03,
        "error_sleep": 0.03,
        "lease_seconds": 30,
        "backoff_base": 0.05,
        "backoff_max": 0.2,
        "global_interval": 0.01,
        "soap_timeout": 1,
        "soap_retry": 2,
        "soap_url": SOAP_URL,
    }
    settings = Settings(**values)
    dsn = f"{host}/{port}:fnsadapter_test.fdb"

    # Ждём готовности сервера и автоматически созданной базы данных.
    last_error = None
    for _ in range(60):
        try:
            with connect(dsn, user="SYSDBA", password=ADMIN, charset="UTF8"):
                last_error = None
                break
        except Exception as exc:  # Ожидание готовности контейнера.
            last_error = exc
            time.sleep(1)
    if last_error:
        raise RuntimeError("Firebird test container did not become ready") from last_error

    bootstrap_sql = (ROOT / "src/fnsadapter/database/firebird/bootstrap/bootstrap.tpl.sql").read_text()
    from string import Template

    bootstrap_sql = Template(bootstrap_sql).substitute(
        database_app_user_name=values["database_app_user_name"],
        database_app_user_pass=APP_PASSWORD,
        database_migrate_user_name=values["database_migrate_user_name"],
        database_migrate_user_pass=MIGRATE_PASSWORD,
    )
    with connect(dsn, user="SYSDBA", password=ADMIN, charset="UTF8") as conn:
        execute_script(conn, bootstrap_sql, "^")

    migrations = ROOT / "src/fnsadapter/database/firebird/migrate/versions"
    with connect(dsn, user="fns_migrate", password=MIGRATE_PASSWORD, charset="UTF8") as conn:
        for path in sorted(migrations.glob("*.sql")):
            source = path.read_text()
            delimiter = "^" if "SET TERM ^" in source else ";"
            execute_script(conn, source, delimiter)

    return settings


@pytest.fixture(autouse=True)
def configure_settings(monkeypatch: pytest.MonkeyPatch, database_settings: Settings):
    # Приложение и фоновые обработчики используют единый набор настроек тестовой БД.
    monkeypatch.setattr("fnsadapter.core.config.get_settings", lambda: database_settings)
    monkeypatch.setattr("fnsadapter.database.protocol.get_settings", lambda: database_settings)
    monkeypatch.setattr("fnsadapter.engine.dispatcher.get_settings", lambda: database_settings)
    monkeypatch.setattr("fnsadapter.soap.client.get_settings", lambda: database_settings)
    monkeypatch.setattr("fnsadapter.database.firebird.protocol.get_settings", lambda: database_settings)
    monkeypatch.setattr("fnsadapter.database.firebird.bootstrap.runner.get_settings", lambda: database_settings)
    monkeypatch.setattr("fnsadapter.database.firebird.migrate.runner.get_settings", lambda: database_settings)


@pytest.fixture
def db_connection(database_settings: Settings):
    dsn = f"{database_settings.database_host}/{database_settings.database_port}:{database_settings.database_name}"
    with connect(
        dsn,
        user=database_settings.database_app_user_name,
        password=database_settings.database_app_user_pass,
        charset=database_settings.database_charset,
    ) as conn:
        yield conn


@pytest.fixture
def admin_connection(database_settings: Settings):
    dsn = f"{database_settings.database_host}/{database_settings.database_port}:{database_settings.database_name}"
    with connect(dsn, user="SYSDBA", password=ADMIN, charset="UTF8") as conn:
        yield conn


@pytest.fixture(autouse=True)
def clean_database(admin_connection):
    # Изолируем тестовые сценарии, не затрагивая схему.
    cur = admin_connection.cursor()
    for table in ("soap_log", "request_queue", "user_partner_permissions", "users"):
        cur.execute(f"DELETE FROM {table}")
    admin_connection.commit()


@pytest.fixture
def soap_mock():
    # Весь SOAP-трафик перехватывается локальным мок-сервером; сеть ФНС не вызывается.
    with respx.mock(assert_all_called=False) as router:
        def emulator(request):
            body = request.content.decode("utf-8", errors="replace")
            if "SendMessageRequest" in body:
                payload = "<SendMessageResponse><MessageId>mock-message-id</MessageId></SendMessageResponse>"
            elif "GetMessageRequest" in body:
                payload = "<GetMessageResponse><ProcessingStatus>PROCESSING</ProcessingStatus></GetMessageResponse>"
            else:
                payload = "<GetBindPartnerStatusResponse><Result>IN_PROGRESS</Result></GetBindPartnerStatusResponse>"
            return Response(200, text=f"<Envelope><Body>{payload}</Body></Envelope>")
        router.post(SOAP_URL).mock(side_effect=emulator)
        yield router


@pytest.fixture
def client(database_settings: Settings, soap_mock):
    app = create_app(database_settings)
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def api_and_db(client: TestClient, db_connection):
    def query(sql: str, params: tuple = ()):
        cur = db_connection.cursor()
        cur.execute(sql, params)
        return cur.fetchall()
    return client, query


@pytest.fixture
def frozen_clock():
    with freeze_time("2026-12-25 12:00:00", tick=True):
        yield
