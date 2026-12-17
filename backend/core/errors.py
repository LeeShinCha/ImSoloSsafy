"""오류 형식 하나로 통일: {"code": "...", "message": "..."} (ADR-005, T-02)."""

import logging
from typing import Any

from django.http import Http404, HttpRequest, HttpResponse
from ninja import NinjaAPI
from ninja.errors import AuthenticationError, HttpError, ValidationError

logger = logging.getLogger(__name__)


class ApiError(Exception):
    """서비스·라우터에서 던지는 업무 오류. code는 docs/error-codes.md에 등록한다."""

    status: int = 400

    def __init__(self, code: str, message: str, status: int | None = None, **extra: Any) -> None:
        """extra는 응답에 그대로 붙는다 (예: kind, scope, missing). 개인정보를 넣지 않는다."""
        super().__init__(message)
        self.code = code
        self.message = message
        self.extra = extra
        if status is not None:
            self.status = status


class NotFound(ApiError):
    status = 404


class Conflict(ApiError):
    status = 409


def _body(code: str, message: str, extra: dict[str, Any] | None = None) -> dict[str, Any]:
    return {"code": code, "message": message, **(extra or {})}


def install_error_handlers(api: NinjaAPI) -> None:
    @api.exception_handler(ApiError)
    def _api_error(request: HttpRequest, exc: ApiError) -> HttpResponse:
        return api.create_response(request, _body(exc.code, exc.message, exc.extra), status=exc.status)

    @api.exception_handler(ValidationError)
    def _validation(request: HttpRequest, exc: ValidationError) -> HttpResponse:
        # 어떤 필드가 틀렸는지만 알려 주고 입력값은 되돌려 보내지 않는다 (PII 방지)
        fields = sorted({".".join(str(p) for p in e.get("loc", [])[1:]) for e in exc.errors})
        message = "요청 형식이 올바르지 않습니다" + (f": {', '.join(f for f in fields if f)}" if fields else "")
        return api.create_response(request, _body("VALIDATION_ERROR", message), status=422)

    @api.exception_handler(AuthenticationError)
    def _unauthenticated(request: HttpRequest, exc: AuthenticationError) -> HttpResponse:
        return api.create_response(request, _body("UNAUTHENTICATED", "로그인이 필요합니다"), status=401)

    @api.exception_handler(Http404)
    def _not_found(request: HttpRequest, exc: Http404) -> HttpResponse:
        return api.create_response(request, _body("NOT_FOUND", "찾을 수 없습니다"), status=404)

    @api.exception_handler(HttpError)
    def _http_error(request: HttpRequest, exc: HttpError) -> HttpResponse:
        return api.create_response(request, _body("HTTP_ERROR", str(exc)), status=exc.status_code)

    @api.exception_handler(Exception)
    def _unexpected(request: HttpRequest, exc: Exception) -> HttpResponse:
        logger.exception("unhandled error on %s %s", request.method, request.path)
        return api.create_response(request, _body("INTERNAL_ERROR", "잠시 후 다시 시도해 주세요"), status=500)


def page_not_found(request: HttpRequest, exception: Exception) -> HttpResponse:
    """URL 자체가 없을 때도 /api/ 아래는 같은 오류 형식으로 답한다."""
    from django.http import JsonResponse
    from django.views.defaults import page_not_found as html_not_found

    if request.path.startswith("/api/"):
        return JsonResponse(_body("NOT_FOUND", "찾을 수 없습니다"), status=404)
    return html_not_found(request, exception)
