from datetime import datetime
from typing import Literal

from django.http import HttpRequest
from ninja import Router, Schema, Status
from pydantic import Field

from accounts.services import (
    AuthService,
    BasicInfo,
    ConsentService,
    ProfileOptions,
    SignupInput,
    basic_info,
    profile_options,
    update_basics,
)
from accounts.tokens import TokenPair

router = Router(tags=["auth"])


class ErrorOut(Schema):
    code: str
    message: str


class ConsentErrorOut(ErrorOut):
    kind: str | None = None


class OtpIn(Schema):
    email: str = Field(max_length=255)


class MessageOut(Schema):
    message: str


class ProfileOptionsOut(Schema):
    generations: list[int]
    min_birth_year: int
    max_birth_year: int
    classes: dict[str, int]


class BasicInfoIn(Schema):
    real_name: str = Field(min_length=1, max_length=50)
    campus: Literal["SEOUL", "DAEJEON", "GUMI", "GWANGJU", "BUSAN"]
    class_group: str = Field(min_length=1, max_length=20)
    generation: int = Field(ge=1, le=99)
    birth_year: int


class SignupIn(BasicInfoIn):
    gender: Literal["MALE", "FEMALE"]
    terms_agreed: bool
    privacy_agreed: bool
    community_policy_agreed: bool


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


@router.get("/auth/profile-options", response=ProfileOptionsOut, auth=None, summary="프로필 입력 범위")
def get_options(request: HttpRequest) -> ProfileOptions:
    return profile_options()


@router.get("/me/basics", response=BasicInfoIn, summary="본인의 가입 기본 정보")
def get_basics(request: HttpRequest) -> BasicInfo:
    return basic_info(request.auth)  # type: ignore[attr-defined]


@router.put("/me/basics", response={204: None, 422: ErrorOut}, summary="본인의 가입 기본 정보 수정")
def put_basics(request: HttpRequest, data: BasicInfoIn) -> Status[None]:
    update_basics(request.auth.id, BasicInfo(**data.dict()))  # type: ignore[attr-defined]
    return Status(204, None)


@router.post("/auth/otp", response={202: MessageOut, 422: ErrorOut}, auth=None, summary="인증 코드 메일 요청")
def request_otp(request: HttpRequest, data: OtpIn) -> Status[dict[str, str]]:
    """허용 도메인이든 아니든, 가입했든 아니든 같은 응답을 준다 (가입 가능 여부를 알 수 없게)."""
    AuthService.request_otp(data.email)
    return Status(202, {"message": "메일함을 확인해 주세요. 메일이 오지 않으면 1분 뒤 다시 요청해 주세요."})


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


ConsentKind = Literal[
    "TERMS",
    "PRIVACY",
    "COMMUNITY_POLICY",
    "DATING_ADULT",
    "SENSITIVE_RELIGION",
    "PHOTO_PROCESSING",
    "CASE_AI_PROCESSING",
    "CASE_PUBLIC",
    "PUSH",
]


class ConsentIn(Schema):
    kind: ConsentKind


class ConsentOut(Schema):
    kind: str
    required: bool
    agreed: bool
    version: str | None
    agreed_at: datetime | None
    current_version: str
    needs_renewal: bool


@router.get("/me/consents", response=list[ConsentOut], summary="내 동의 상태")
def list_consents(request: HttpRequest) -> list[dict[str, object]]:
    return ConsentService.list(request.auth.id)  # type: ignore[attr-defined]


@router.post(
    "/me/consents", response={200: list[ConsentOut], 403: ErrorOut, 422: ErrorOut}, summary="동의 (현재 문서 버전)"
)
def agree_consent(request: HttpRequest, data: ConsentIn) -> list[dict[str, object]]:
    ConsentService.agree(request.auth.id, data.kind)  # type: ignore[attr-defined]
    return ConsentService.list(request.auth.id)  # type: ignore[attr-defined]


@router.delete(
    "/me/consents/{kind}",
    response={200: list[ConsentOut], 409: ConsentErrorOut, 422: ErrorOut},
    summary="동의 철회 (필수 동의는 탈퇴로만)",
)
def withdraw_consent(request: HttpRequest, kind: ConsentKind) -> list[dict[str, object]]:
    ConsentService.withdraw(request.auth.id, kind)  # type: ignore[attr-defined]
    return ConsentService.list(request.auth.id)  # type: ignore[attr-defined]
