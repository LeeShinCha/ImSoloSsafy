from typing import Literal

from django.http import HttpRequest
from ninja import Router, Schema, Status
from pydantic import Field

from accounts.services import AuthService, SignupInput
from accounts.tokens import TokenPair

router = Router(tags=["auth"])


class ErrorOut(Schema):
    code: str
    message: str


class OtpIn(Schema):
    email: str = Field(max_length=255)


class MessageOut(Schema):
    message: str


class SignupIn(Schema):
    gender: Literal["MALE", "FEMALE"]
    birth_year: int
    terms_agreed: bool
    privacy_agreed: bool


class VerifyIn(Schema):
    email: str = Field(max_length=255)
    code: str = Field(min_length=6, max_length=6)
    signup: SignupIn | None = None


class TokenOut(Schema):
    access: str
    refresh: str
    expires_in: int
    is_new_user: bool = False


class RefreshIn(Schema):
    refresh: str = Field(max_length=200)


def _tokens(pair: TokenPair, is_new_user: bool = False) -> dict[str, object]:
    return {"access": pair.access, "refresh": pair.refresh, "expires_in": pair.expires_in, "is_new_user": is_new_user}


@router.post("/auth/otp", response={202: MessageOut, 422: ErrorOut}, auth=None, summary="인증 코드 메일 요청")
def request_otp(request: HttpRequest, data: OtpIn) -> Status[dict[str, str]]:
    """명단에 있든 없든 같은 응답을 준다 (명단 포함 여부를 알 수 없게)."""
    AuthService.request_otp(data.email)
    return Status(202, {"message": "SSAFY 메일함을 확인해 주세요. 메일이 오지 않으면 1분 뒤 다시 요청해 주세요."})


@router.post(
    "/auth/verify",
    response={200: TokenOut, 400: ErrorOut, 403: ErrorOut, 409: ErrorOut, 422: ErrorOut},
    auth=None,
    summary="인증 코드 확인 → 토큰 발급 (처음이면 가입)",
)
def verify(request: HttpRequest, data: VerifyIn) -> dict[str, object]:
    signup = SignupInput(**data.signup.dict()) if data.signup else None
    result = AuthService.verify_otp(data.email, data.code, signup)
    return _tokens(result.tokens, result.is_new_user)


@router.post("/auth/refresh", response={200: TokenOut, 401: ErrorOut}, auth=None, summary="토큰 갱신 (회전)")
def refresh(request: HttpRequest, data: RefreshIn) -> dict[str, object]:
    return _tokens(AuthService.refresh(data.refresh))


@router.post("/auth/logout", response={204: None}, auth=None, summary="로그아웃 (이 기기의 토큰 폐기)")
def logout(request: HttpRequest, data: RefreshIn) -> Status[None]:
    AuthService.logout(data.refresh)
    return Status(204, None)


@router.delete("/me", response={204: None}, summary="탈퇴 (모든 개인정보 즉시 삭제)")
def withdraw_me(request: HttpRequest) -> Status[None]:
    AuthService.withdraw(request.auth.id)  # type: ignore[attr-defined]
    return Status(204, None)
