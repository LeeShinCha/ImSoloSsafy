from typing import Literal

from django.http import HttpRequest, HttpResponse
from ninja import File, Router, Schema, Status
from ninja.files import UploadedFile
from pydantic import Field

from accounts import selectors as accounts
from accounts.auth import requires_consent
from core.errors import ApiError, NotFound
from profiles import selectors
from profiles.models import MAX_PHOTO_BYTES
from profiles.services import PhotoService, ProfileInput, ProfileService

router = Router(tags=["profiles"])

Religion = Literal["NONE", "CHRISTIAN", "CATHOLIC", "BUDDHIST", "OTHER"]
SnsVisibility = Literal["HIDDEN", "MATCHED_ONLY", "RECOMMENDED"]


class ErrorOut(Schema):
    code: str
    message: str


class ProfileIn(Schema):
    """이름·캠퍼스는 가입 정보라서 받지 않는다."""

    bio: str | None = Field(default=None, max_length=300)
    hide_campus: bool = False
    match_campuses: list[str] = Field(default_factory=list, description="추천받을 캠퍼스. 비우면 전체")
    interest_ids: list[int] = Field(default_factory=list)
    mbti: str | None = Field(default=None, max_length=4)
    religion: Religion | None = Field(default=None, description="SENSITIVE_RELIGION 동의가 있어야 저장된다")
    height_cm: int | None = None
    sns_handle: str | None = Field(default=None, max_length=60)
    sns_visibility: SnsVisibility = "MATCHED_ONLY"
    date_styles: list[str] = Field(default_factory=list)
    hashtags: list[str] = Field(default_factory=list, description="5개까지")


class MyPhotoOut(Schema):
    id: int
    is_primary: bool
    review_status: str = Field(description="PENDING 검수 중 / APPROVED / REJECTED")
    url: str
    thumb_url: str


class MyProfileOut(Schema):
    """내 프로필. 이메일·반은 넣지 않는다."""

    name: str = Field(description="실명 (가입 정보, 수정 불가)")
    campus: str | None = Field(description="내 캠퍼스 (가입 정보, 수정 불가)")
    bio: str | None
    hide_campus: bool
    match_campuses: list[str]
    interest_ids: list[int]
    mbti: str | None
    religion: str | None
    height_cm: int | None
    sns_handle: str | None
    sns_visibility: str
    date_styles: list[str]
    hashtags: list[str]
    photos: list[MyPhotoOut]


class InterestOut(Schema):
    id: int
    category: str
    name: str


def _out(user_id: object) -> dict[str, object]:
    profile = selectors.get_profile(user_id)  # type: ignore[arg-type]
    if profile is None:
        raise NotFound("PROFILE_NOT_FOUND", "프로필을 먼저 만들어 주세요")
    uid = profile.user_id
    return {
        "name": accounts.real_names([uid]).get(uid, ""),
        "campus": accounts.campus_of(uid),
        "bio": profile.bio,
        "hide_campus": profile.hide_campus,
        "match_campuses": profile.match_campuses,
        "interest_ids": selectors.interest_ids_of(uid),
        "mbti": profile.mbti,
        "religion": profile.religion,
        "height_cm": profile.height_cm,
        "sns_handle": profile.sns_handle,
        "sns_visibility": profile.sns_visibility,
        "date_styles": profile.date_styles,
        "hashtags": profile.hashtags,
        "photos": selectors.my_photos(uid),
    }


@router.get("/me/profile", response={200: MyProfileOut, 404: ErrorOut}, summary="내 프로필")
def get_my_profile(request: HttpRequest) -> dict[str, object]:
    return _out(request.auth.id)  # type: ignore[attr-defined]


@router.put(
    "/me/profile",
    response={200: MyProfileOut, 403: ErrorOut, 422: ErrorOut},
    summary="내 프로필 만들기·수정",
)
def put_my_profile(request: HttpRequest, data: ProfileIn) -> dict[str, object]:
    user_id = request.auth.id  # type: ignore[attr-defined]
    ProfileService.save(user_id, ProfileInput(**data.dict()))
    return _out(user_id)


@router.get("/interests", response=list[InterestOut], summary="관심사 목록")
def list_interests(request: HttpRequest) -> list[object]:
    return list(selectors.all_interests())


# ---------------------------------------------------------------- 사진 (T1-02)


@router.get("/me/photos", response=list[MyPhotoOut], summary="내 사진과 검수 상태")
def list_my_photos(request: HttpRequest) -> list[dict[str, object]]:
    return selectors.my_photos(request.auth.id)  # type: ignore[attr-defined]


@router.post(
    "/me/photos",
    response={201: list[MyPhotoOut], 403: ErrorOut, 409: ErrorOut, 422: ErrorOut},
    summary="사진 올리기 (JPEG·PNG·WebP 5MB, 승인 뒤 공개)",
)
@requires_consent("PHOTO_PROCESSING")
def upload_photo(request: HttpRequest, file: File[UploadedFile]) -> Status[list[dict[str, object]]]:
    user_id = request.auth.id  # type: ignore[attr-defined]
    PhotoService.upload(user_id, file.read(MAX_PHOTO_BYTES + 1))  # 한도를 넘는 파일을 다 읽지 않는다
    return Status(201, selectors.my_photos(user_id))


@router.post(
    "/me/photos/{int:photo_id}/primary", response={200: list[MyPhotoOut], 404: ErrorOut}, summary="대표 사진 정하기"
)
def set_primary_photo(request: HttpRequest, photo_id: int) -> list[dict[str, object]]:
    user_id = request.auth.id  # type: ignore[attr-defined]
    PhotoService.set_primary(user_id, photo_id)
    return selectors.my_photos(user_id)


@router.delete("/me/photos/{int:photo_id}", response={200: list[MyPhotoOut], 404: ErrorOut}, summary="사진 삭제")
def delete_photo(request: HttpRequest, photo_id: int) -> list[dict[str, object]]:
    user_id = request.auth.id  # type: ignore[attr-defined]
    PhotoService.delete(user_id, photo_id)
    return selectors.my_photos(user_id)


@router.get("/photos/{token}", auth=None, summary="사진 열기 (서명 주소, 열 때마다 권한 확인)")
def open_photo(request: HttpRequest, token: str) -> HttpResponse:
    data = selectors.open_photo(token)
    if data is None:
        raise ApiError("PHOTO_FORBIDDEN", "볼 수 없는 사진입니다", status=403)
    return HttpResponse(
        data,
        content_type="image/jpeg",
        headers={"Cache-Control": "private, max-age=60", "X-Content-Type-Options": "nosniff"},
    )
