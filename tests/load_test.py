import time

import pytest


@pytest.mark.load
def test_mini_load_all_valid_requests_are_queued_and_dispatched(api_and_db, frozen_clock):
    client, query = api_and_db
    total = 25
    for index in range(total):
        inn = f"{400000000000 + index:012d}"
        response = client.post("/api/users/bind", json={
            "full_name": f"Нагрузочный {index}",
            "inn": inn,
            "phone": f"7999000{index:04d}",
            "permissions": ["INCOME_LIST"],
        })
        assert response.status_code == 202
    assert query("SELECT COUNT(*) FROM users")[0][0] == total
    assert query("SELECT COUNT(*) FROM request_queue")[0][0] == total
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        done = query("SELECT COUNT(*) FROM soap_log")[0][0]
        if done >= total * 2:
            break
        time.sleep(0.03)
    assert query("SELECT COUNT(*) FROM soap_log")[0][0] >= total * 2
    assert query("SELECT COUNT(*) FROM request_queue WHERE status IN ('PENDING', 'RUNNING')")[0][0] <= total
