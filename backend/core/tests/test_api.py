import logging

import pytest
from django.test import Client
from ninja import NinjaAPI, Schema
from ninja.testing import TestClient

from core.auth import JWTAuth
from core.errors import ApiError, Conflict, install_error_handlers
from core.logging import PiiMaskingFilter, mask


@pytest.mark.django_db
def test_health_returns_200() -> None:
    response = Client().get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}


def test_openapi_document_is_public() -> None:
    response = Client().get("/api/v1/openapi.json")
    assert response.status_code == 200


def test_protected_endpoint_without_token_is_401_in_error_format() -> None:
    response = TestClient(_api()).get("/me")
    assert response.status_code == 401
    assert response.json() == {"code": "UNAUTHENTICATED", "message": "로그인이 필요합니다"}


class _In(Schema):
    nickname: str
    birth_year: int


def _api() -> NinjaAPI:
    api = NinjaAPI(urls_namespace="test-errors")
    install_error_handlers(api)

    @api.post("/echo")
    def echo(request, data: _In) -> dict[str, str]:  # type: ignore[no-untyped-def]
        return {"ok": data.nickname}

    @api.get("/conflict")
    def conflict(request) -> None:  # type: ignore[no-untyped-def]
        raise Conflict("NICKNAME_TAKEN", "이미 쓰는 닉네임입니다")

    @api.get("/me", auth=JWTAuth())
    def me(request) -> dict[str, str]:  # type: ignore[no-untyped-def]
        return {"id": str(request.auth)}

    @api.get("/boom")
    def boom(request) -> None:  # type: ignore[no-untyped-def]
        raise RuntimeError("secret kim@ssafy.com")

    return api


def test_validation_error_has_code_and_message_without_echoing_input() -> None:
    client = TestClient(_api())
    response = client.post("/echo", json={"nickname": "kim@ssafy.com", "birth_year": "not-a-year"})
    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "VALIDATION_ERROR"
    assert set(body) == {"code", "message"}
    assert "birth_year" in body["message"]
    assert "kim@ssafy.com" not in response.content.decode()


def test_api_error_uses_its_status_and_code() -> None:
    response = TestClient(_api()).get("/conflict")
    assert response.status_code == 409
    assert response.json() == {"code": "NICKNAME_TAKEN", "message": "이미 쓰는 닉네임입니다"}


def test_unexpected_error_hides_details() -> None:
    response = TestClient(_api()).get("/boom")
    assert response.status_code == 500
    assert response.json()["code"] == "INTERNAL_ERROR"
    assert "kim@" not in response.content.decode()


def test_api_error_default_status() -> None:
    assert ApiError("X", "y").status == 400


def test_mask_hides_emails_and_phone_numbers() -> None:
    assert mask("login kim.minjun@ssafy.com from 010-1234-5678") == "login [EMAIL] from [PHONE]"


def test_logging_filter_masks_message_args_and_exceptions(caplog: pytest.LogCaptureFixture) -> None:
    logger = logging.getLogger("test.pii")
    logger.addFilter(PiiMaskingFilter())
    try:
        with caplog.at_level(logging.INFO, logger="test.pii"):
            logger.info("otp requested for %s", "lee@ssafy.com")
            try:
                raise ValueError("bad park@ssafy.com")
            except ValueError:
                logger.exception("failed")
    finally:
        logger.filters.clear()
    text = caplog.text
    assert "lee@ssafy.com" not in text and "park@ssafy.com" not in text
    assert "[EMAIL]" in text


@pytest.mark.django_db
def test_unknown_api_path_returns_error_format() -> None:
    response = Client().get("/api/v1/does-not-exist")
    assert response.status_code == 404
    assert response.json() == {"code": "NOT_FOUND", "message": "찾을 수 없습니다"}
