import pytest

SEEDS = [
    (21001, "Иванов", "123456789011", "79990000011", ["INCOME_LIST"], 202),
    (21002, "", "123456789012", "79990000012", ["INCOME_LIST"], 422),
    (21003, "Петров", "123", "79990000013", ["INCOME_LIST"], 422),
    (21004, "Сидоров", "123456789014", "phone", ["INCOME_LIST"], 422),
    (21005, "Орлов", "123456789015", "79990000015", ["UNKNOWN"], 422),
    (21006, "Ким", "123456789016", "79990000016", ["TAX_PAYMENT", "TAX_PAYMENT"], 202),
]


@pytest.mark.fuzz
@pytest.mark.parametrize(("seed", "name", "inn", "phone", "permissions", "expected"), SEEDS)
def test_seeded_api_fuzz(api_and_db, frozen_clock, seed, name, inn, phone, permissions, expected):
    client, query = api_and_db
    response = client.post("/api/users/bind", json={
        "full_name": name, "inn": inn, "phone": phone, "permissions": permissions,
    })
    assert response.status_code == expected, f"seed={seed}"
    count = query("SELECT COUNT(*) FROM users WHERE requested_inn = ?", (inn,))[0][0]
    assert count == (1 if expected == 202 else 0), f"seed={seed}"
