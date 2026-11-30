from django.http import HttpRequest
from ninja import Router, Schema
from pydantic import Field

from accounts import selectors as accounts
from core.errors import NotFound
from profiles import selectors
from profiles.services import ProfileInput, ProfileService

router = Router(tags=["profiles"])


class ErrorOut(Schema):
    code: str
    message: str


class ProfileIn(Schema):
    nickname: str = Field(max_length=20)
    intro: str | None = Field(default=None, max_length=100)
    hide_campus: bool = False
    match_campuses: list[str] = Field(default_factory=list, description="추천받을 캠퍼스. 비우면 전체")
    interest_ids: list[int] = Field(default_factory=list)


class MyProfileOut(Schema):
    """내 프로필. 실명·이메일·반은 넣지 않는다 (T-08)."""

    nickname: str
    intro: str | None
    campus: str | None = Field(description="내 캠퍼스 (명단 기준, 수정 불가)")
    hide_campus: bool
    match_campuses: list[str]
    interest_ids: list[int]


class InterestOut(Schema):
    id: int
    category: str
    name: str


def _out(user_id: object) -> dict[str, object]:
    profile = selectors.get_profile(user_id)  # type: ignore[arg-type]
    if profile is None:
        raise NotFound("PROFILE_NOT_FOUND", "프로필을 먼저 만들어 주세요")
    return {
        "nickname": profile.nickname,
        "intro": profile.intro,
        "campus": accounts.campus_of(profile.user_id),
        "hide_campus": profile.hide_campus,
        "match_campuses": profile.match_campuses,
        "interest_ids": selectors.interest_ids_of(profile.user_id),
    }


@router.get("/me/profile", response={200: MyProfileOut, 404: ErrorOut}, summary="내 프로필")
def get_my_profile(request: HttpRequest) -> dict[str, object]:
    return _out(request.auth.id)  # type: ignore[attr-defined]


@router.put(
    "/me/profile",
    response={200: MyProfileOut, 409: ErrorOut, 422: ErrorOut},
    summary="내 프로필 만들기·수정",
)
def put_my_profile(request: HttpRequest, data: ProfileIn) -> dict[str, object]:
    user_id = request.auth.id  # type: ignore[attr-defined]
    ProfileService.save(user_id, ProfileInput(**data.dict()))
    return _out(user_id)


@router.get("/interests", response=list[InterestOut], summary="관심사 목록")
def list_interests(request: HttpRequest) -> list[object]:
    return list(selectors.all_interests())
