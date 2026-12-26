import pytest


@pytest.mark.functional
def test_bind_persists_user_permissions_and_queue(api_and_db, frozen_clock):
    client, query = api_and_db
    inn = "123456789002"
    response = client.post("/api/users/bind", json={
        "full_name": "Иванов Иван",
        "inn": inn,
        "phone": "+79990000002",
        "permissions": ["INCOME_LIST", "TAX_PAYMENT"],
    })
    assert response.status_code == 202
    user = query(
        "SELECT id, full_name, requested_inn, phone, connection_status FROM users WHERE requested_inn = ?",
        (inn,),
    )[0]
    assert user[1:] == ("Иванов Иван", inn, "79990000002", "PENDING")
    assert query(
        "SELECT p.code FROM user_partner_permissions up JOIN partner_permissions p ON p.id = up.permission_id WHERE up.user_id = ? ORDER BY p.code",
        (user[0],),
    ) == [("INCOME_LIST",), ("TAX_PAYMENT",)]
    queue = query("SELECT task_type, status, max_attempts FROM request_queue WHERE user_id = ?", (user[0],))
    assert len(queue) == 1
    # Фоновый диспетчер может успеть взять задание между POST и проверкой.
    assert queue[0][0] == "SEND_MESSAGE"
    assert queue[0][1] in {"PENDING", "RUNNING"}
    assert queue[0][2] == 2


@pytest.mark.functional
def test_duplicate_bind_is_conflict_and_does_not_duplicate_rows(api_and_db, frozen_clock):
    client, query = api_and_db
    payload = {
        "full_name": "Петров Пётр",
        "inn": "123456789003",
        "phone": "79990000003",
        "permissions": ["INCOME_LIST"],
    }
    assert client.post("/api/users/bind", json=payload).status_code == 202
    assert client.post("/api/users/bind", json=payload).status_code == 409
    assert query("SELECT COUNT(*) FROM users WHERE requested_inn = ?", (payload["inn"],))[0][0] == 1
    assert query("SELECT COUNT(*) FROM request_queue")[0][0] == 1


@pytest.mark.functional
@pytest.mark.parametrize("payload", [
    {"full_name": "", "inn": "123456789004", "phone": "79990000004", "permissions": ["INCOME_LIST"]},
    {"full_name": "Тест", "inn": "123", "phone": "79990000004", "permissions": ["INCOME_LIST"]},
    {"full_name": "Тест", "inn": "123456789005", "phone": "invalid", "permissions": ["INCOME_LIST"]},
    {"full_name": "Тест", "inn": "123456789006", "phone": "79990000004", "permissions": ["UNKNOWN"]},
    {"full_name": "Тест", "inn": "123456789007", "phone": "79990000004", "permissions": ["INCOME_REGISTRATION"]},
])
def test_invalid_bind_is_rejected_without_database_writes(api_and_db, payload, frozen_clock):
    client, query = api_and_db
    assert client.post("/api/users/bind", json=payload).status_code == 422
    assert query("SELECT COUNT(*) FROM users")[0][0] == 0
    assert query("SELECT COUNT(*) FROM request_queue")[0][0] == 0


@pytest.mark.functional
def test_get_unknown_user_and_history_return_not_found(api_and_db):
    client, _ = api_and_db
    assert client.get("/api/users/123456789099").status_code == 404
    assert client.get("/api/users/history/123456789099").status_code == 404


@pytest.mark.functional
def test_history_contains_mocked_soap_audit_after_dispatch(api_and_db, frozen_clock):
    client, query = api_and_db
    inn = "123456789008"
    assert client.post("/api/users/bind", json={
        "full_name": "Сидоров Сидор",
        "inn": inn,
        "phone": "79990000008",
        "permissions": ["INCOME_LIST"],
    }).status_code == 202
    # Ожидаем выполнения первого шага очереди; SOAP доступен только через локальный мок.
    import time
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline:
        rows = query("SELECT COUNT(*) FROM soap_log")
        if rows[0][0] >= 2:
            break
        time.sleep(0.02)
    assert query("SELECT COUNT(*) FROM soap_log")[0][0] >= 2
    history = client.get(f"/api/users/history/{inn}")
    assert history.status_code == 200
    assert len(history.json()["items"]) >= 2
