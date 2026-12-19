from http import HTTPStatus

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.exception_handlers import register_exception_handlers
from app.core.exceptions import NotFoundError


def make_client() -> TestClient:
    app = FastAPI()
    register_exception_handlers(app)

    @app.get("/missing")
    def missing() -> None:
        raise NotFoundError("Thing 7 not found")

    @app.get("/boom")
    def boom() -> None:
        raise RuntimeError("secret internal detail")

    @app.get("/items/{item_id}")
    def item(item_id: int) -> dict[str, int]:
        return {"id": item_id}

    # Return the 500 response instead of re-raising the error into the test.
    return TestClient(app, raise_server_exceptions=False)


def test_app_error_uses_its_status_and_code() -> None:
    response = make_client().get("/missing")

    assert response.status_code == HTTPStatus.NOT_FOUND
    assert response.json() == {"detail": "Thing 7 not found", "code": "not_found"}


def test_unknown_route_has_the_same_shape() -> None:
    response = make_client().get("/nope")

    assert response.status_code == HTTPStatus.NOT_FOUND
    assert response.json()["code"] == "http_error"


def test_validation_error_lists_the_bad_fields() -> None:
    response = make_client().get("/items/abc")

    assert response.status_code == HTTPStatus.UNPROCESSABLE_CONTENT
    body = response.json()
    assert body["code"] == "validation_error"
    assert body["errors"][0]["loc"] == ["path", "item_id"]


def test_unexpected_error_hides_its_message() -> None:
    response = make_client().get("/boom")

    assert response.status_code == HTTPStatus.INTERNAL_SERVER_ERROR
    assert response.json() == {"detail": "Something went wrong", "code": "internal_error"}
