import pytest
from fastapi.testclient import TestClient

from fnsadapter.api.app import create_app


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
    assert client.get("/docs").status_code == 200
    assert client.get("/redoc").status_code == 404
    schema = client.get("/openapi.json")
    assert schema.status_code == 200
    info = schema.json()["info"]
    assert info["title"] == "fnsadapter"
    assert info["version"] == "0.1.0"
    assert info["description"] == "REST API для асинхронной привязки самозанятых к партнёрам через ФНС."
    for bad_inn in ("12345678901a", "١٢٣٤٥٦٧٨٩٠١٢"):
        invalid = client.post("/api/users/bind", json={
            "full_name": "Тестовый Пользователь",
            "inn": bad_inn,
            "phone": "+79990000001",
            "permissions": ["INCOME_LIST"],
        })
        assert invalid.status_code == 422
        assert invalid.json()["detail"][0]["msg"] == "Value error, INN must contain 12 digits"


@pytest.mark.smoke
def test_production_mode_disables_docs(database_settings):
    production_app = create_app(database_settings.model_copy(update={"is_production": True}))
    client = TestClient(production_app)
    assert client.get("/docs").status_code == 404
    assert client.get("/openapi.json").status_code == 404
    assert client.get("/redoc").status_code == 404
