import pytest


@pytest.mark.smoke
def test_every_public_api_route(client):
    inn = "123456789001"
    response = client.post("/api/users/bind", json={
        "full_name": "Тестовый Пользователь",
        "inn": inn,
        "phone": "+79990000001",
        "permissions": ["INCOME_LIST"],
    })
    assert response.status_code == 202
    assert response.headers["location"] == f"/api/users/{inn}"
    assert client.get(f"/api/users/{inn}").status_code == 200
    assert client.get(f"/api/users/history/{inn}").status_code == 200
    assert client.get("/openapi.json").status_code == 200
