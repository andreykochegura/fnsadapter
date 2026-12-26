import pytest


@pytest.mark.stress
def test_mixed_invalid_and_valid_api_traffic(api_and_db, frozen_clock):
    client, query = api_and_db
    valid_inns = []
    for index in range(80):
        inn = f"{500000000000 + index:012d}"
        response = client.post("/api/users/bind", json={
            "full_name": "Ошибочный запрос",
            "inn": inn,
            "phone": "not-a-phone",
            "permissions": ["INCOME_LIST"],
        })
        assert response.status_code == 422
    for index in range(5):
        inn = f"{600000000000 + index:012d}"
        valid_inns.append(inn)
        response = client.post("/api/users/bind", json={
            "full_name": f"Корректный {index}",
            "inn": inn,
            "phone": f"7999000{index:04d}",
            "permissions": ["INCOME_LIST"],
        })
        assert response.status_code == 202
    assert query("SELECT COUNT(*) FROM users")[0][0] == len(valid_inns)
    assert query("SELECT COUNT(*) FROM request_queue")[0][0] == len(valid_inns)
    assert query("SELECT COUNT(*) FROM users WHERE requested_inn NOT IN (" + ",".join("?" for _ in valid_inns) + ")", tuple(valid_inns))[0][0] == 0
    import time
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        if query("SELECT COUNT(*) FROM soap_log")[0][0] >= len(valid_inns) * 2:
            break
        time.sleep(0.03)
    assert query("SELECT COUNT(*) FROM soap_log")[0][0] >= len(valid_inns) * 2
