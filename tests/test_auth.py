import pytest
from fastapi import APIRouter, Depends
from fastapi.testclient import TestClient

from app.auth import require_service_token
from app.config import Settings, get_settings
from app.main import app

TOKEN = "test-token"

probe_router = APIRouter(dependencies=[Depends(require_service_token)])


@probe_router.get("/_test/protected", include_in_schema=False)
def protected_probe() -> dict[str, bool]:
    return {"ok": True}


app.include_router(probe_router)
client = TestClient(app)


@pytest.fixture
def configured_token():
    def use(token: str) -> None:
        app.dependency_overrides[get_settings] = lambda: Settings(scoring_service_token=token)

    yield use
    app.dependency_overrides.pop(get_settings, None)


def assert_unauthorized(response) -> None:
    assert response.status_code == 401
    assert response.headers["content-type"].startswith("application/problem+json")
    body = response.json()
    assert body["status"] == 401
    assert body["title"] == "Unauthorized"
    assert body["type"] == "about:blank"


def test_missing_header_is_rejected(configured_token):
    configured_token(TOKEN)

    assert_unauthorized(client.get("/_test/protected"))


def test_wrong_header_is_rejected(configured_token):
    configured_token(TOKEN)

    assert_unauthorized(client.get("/_test/protected", headers={"X-Service-Token": "wrong"}))


def test_empty_configured_token_fails_closed(configured_token):
    configured_token("")

    assert_unauthorized(client.get("/_test/protected", headers={"X-Service-Token": ""}))
    assert_unauthorized(client.get("/_test/protected"))


def test_right_token_is_accepted(configured_token):
    configured_token(TOKEN)

    response = client.get("/_test/protected", headers={"X-Service-Token": TOKEN})

    assert response.status_code == 200
    assert response.json() == {"ok": True}


def test_health_needs_no_token(configured_token):
    configured_token(TOKEN)

    response = client.get("/health")

    assert response.status_code == 200
