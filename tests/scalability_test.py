import time
from pathlib import Path

import httpx
import pytest
from testcontainers.core.container import DockerContainer

EMULATOR_SCRIPT = Path(__file__).parent / "mocks" / "soap_mock_server.py"


@pytest.mark.scalability
def test_two_service_containers_share_firebird_and_mock_emulator(database_settings, test_network, db_connection, frozen_clock):
    # Мок эмулятора работает в отдельном контейнере в той же изолированной сети.
    emulator_code = EMULATOR_SCRIPT.read_text(encoding="utf-8")
    emulator = (
        DockerContainer("python:3.13-slim")
        .with_network(test_network)
        .with_network_aliases("soap-mock")
        .with_command(["python", "-u", "-c", emulator_code])
    )
    services = []
    try:
        emulator.start()
        for _ in range(2):
            service = (
                DockerContainer("fnsadapter:test")
                .with_network(test_network)
                .with_exposed_ports(8000)
                .with_env("IS_PRODUCTION", "false")
                .with_env("LOG_LEVEL", "WARNING")
                .with_env("DATABASE_ENGINE", "firebird")
                .with_env("DATABASE_NAME", database_settings.database_name)
                .with_env("DATABASE_HOST", "firebird-db")
                .with_env("DATABASE_PORT", "3050")
                .with_env("DATABASE_CHARSET", "UTF8")
                .with_env("DATABASE_ADMIN_USER_NAME", "SYSDBA")
                .with_env("DATABASE_ADMIN_USER_PASS", "masterkey")
                .with_env("DATABASE_APP_USER_NAME", "fns_app")
                .with_env("DATABASE_APP_USER_PASS", "app_test_password")
                .with_env("DATABASE_MIGRATE_USER_NAME", "fns_migrate")
                .with_env("DATABASE_MIGRATE_USER_PASS", "migrate_test_password")
                .with_env("FIREBIRD_DATA_DIR", database_settings.firebird_data_dir)
                .with_env("IDLE_SLEEP", "0.03")
                .with_env("ERROR_SLEEP", "0.03")
                .with_env("LEASE_SECONDS", "30")
                .with_env("BACKOFF_BASE", "0.05")
                .with_env("BACKOFF_MAX", "0.2")
                .with_env("GLOBAL_INTERVAL", "0.01")
                .with_env("SOAP_TIMEOUT", "1")
                .with_env("SOAP_RETRY", "2")
                .with_env("SOAP_URL", "http://soap-mock:9999/soap")
            )
            service.start()
            services.append(service)

        endpoints = [f"http://{c.get_container_host_ip()}:{c.get_exposed_port(8000)}" for c in services]
        for endpoint in endpoints:
            deadline = time.monotonic() + 45
            while time.monotonic() < deadline:
                try:
                    if httpx.get(endpoint + "/openapi.json", timeout=1).status_code == 200:
                        break
                except httpx.HTTPError:
                    time.sleep(0.5)
            else:
                pytest.fail(f"Service container did not start: {endpoint}")

        for index, endpoint in enumerate(endpoints):
            inn = f"{700000000000 + index:012d}"
            response = httpx.post(endpoint + "/api/users/bind", json={
                "full_name": f"Масштабирование {index}",
                "inn": inn,
                "phone": f"7999000000{index}",
                "permissions": ["INCOME_LIST"],
            }, timeout=5)
            assert response.status_code == 202
    finally:
        for service in reversed(services):
            service.stop()
        emulator.stop()
