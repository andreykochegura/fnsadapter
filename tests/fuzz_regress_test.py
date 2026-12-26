import pytest

# Стабильные регрессионные seeds для ранее найденных граничных случаев API.
REGRESSION_SEEDS = [
    (31001, {"full_name": " ", "inn": "123456789021", "phone": "79990000021", "permissions": ["INCOME_LIST"]}),
    (31002, {"full_name": "Тест", "inn": "１２３４５６７８９０１２", "phone": "79990000022", "permissions": ["INCOME_LIST"]}),
    (31003, {"full_name": "Тест", "inn": "123456789023", "phone": "+", "permissions": ["INCOME_LIST"]}),
    (31004, {"full_name": "Тест", "inn": "123456789024", "phone": "79990000024", "permissions": []}),
    (31005, {"full_name": "Тест", "inn": "123456789025", "phone": "79990000025", "permissions": ["INCOME_REGISTRATION"]}),
]


@pytest.mark.fuzz_regress
@pytest.mark.parametrize(("seed", "payload"), REGRESSION_SEEDS)
def test_regression_seed_is_rejected_without_writes(api_and_db, frozen_clock, seed, payload):
    client, query = api_and_db
    response = client.post("/api/users/bind", json=payload)
    assert response.status_code == 422, f"regression seed={seed}"
    assert query("SELECT COUNT(*) FROM users")[0][0] == 0
