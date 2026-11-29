import json

from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel, Field

from app.main import app
from app.problems import ProblemError, install_handlers, problem_response


class Body(BaseModel):
    hour_of_day: int = Field(ge=0, le=23)


def make_client() -> TestClient:
    test_app = FastAPI()
    install_handlers(test_app)

    @test_app.post("/_test/body")
    def take_body(body: Body) -> dict[str, int]:
        return {"hour_of_day": body.hour_of_day}

    @test_app.get("/_test/conflict")
    def conflict() -> None:
        raise ProblemError(409, "Conflict", "Version already exists")

    return TestClient(test_app)


def test_invalid_body_returns_400_problem():
    response = make_client().post("/_test/body", json={"hour_of_day": 24})

    assert response.status_code == 400
    assert response.headers["content-type"].startswith("application/problem+json")
    body = response.json()
    assert body["title"] == "Bad Request"
    assert body["status"] == 400
    assert isinstance(body["detail"], str)
    assert body["detail"].startswith("hour_of_day: ")


def test_problem_error_returns_its_problem():
    response = make_client().get("/_test/conflict")

    assert response.status_code == 409
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.json() == {
        "type": "about:blank",
        "title": "Conflict",
        "status": 409,
        "detail": "Version already exists",
    }


def test_unknown_path_returns_404_problem():
    response = TestClient(app).get("/does-not-exist")

    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/problem+json")
    body = response.json()
    assert body["status"] == 404
    assert body["title"] == "Not Found"
    assert "detail" not in body


def test_problem_response_omits_missing_detail():
    response = problem_response(500, "X")

    assert response.media_type == "application/problem+json"
    assert json.loads(response.body) == {"type": "about:blank", "title": "X", "status": 500}
