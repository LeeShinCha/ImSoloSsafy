"""종료 단계에 따라 API를 막는다 (T-23). LOCKED: 쓰기 잠금, ENDED 이후: 410."""

import re
from collections.abc import Callable

from django.http import HttpRequest, HttpResponse, JsonResponse

from lifecycle.services import Phase, phase

ALWAYS_OPEN = re.compile(r"^/api/v1/(health|service-status)$")
# D-7 잠금 중에도 허용하는 쓰기: 로그인, 안전(차단·신고·이의 제기), 알림 읽음, 공개 줄이기.
# DELETE는 모두 허용한다 (탈퇴·철회·삭제·해제는 데이터를 줄이기만 한다).
LOCK_EXEMPT = [
    ("POST", re.compile(r"^/api/v1/auth/(otp|verify|refresh|logout)$")),
    ("DELETE", re.compile(r"^/api/v1/")),
    ("POST", re.compile(r"^/api/v1/blocks$")),
    ("POST", re.compile(r"^/api/v1/(reports|appeals)$")),
    ("POST", re.compile(r"^/api/v1/matches/[^/]+/end$")),
    ("POST", re.compile(r"^/api/v1/me/matching/leave$")),  # 매칭 참여 끄기
    ("POST", re.compile(r"^/api/v1/intros/[^/]+/(hide|withdraw)$")),
    # 구현점 2·4의 줄이는 동작: 공개 줄이기, 신청·연결 거절·취소, 모집 철회·취소, 게시판 이의 제기·차단
    ("POST", re.compile(r"^/api/v1/friends/me/visibility$")),
    ("POST", re.compile(r"^/api/v1/friends/requests/[^/]+/(decline|cancel)$")),
    ("POST", re.compile(r"^/api/v1/connections/[^/]+/(decline|cancel)$")),
    ("POST", re.compile(r"^/api/v1/intros/[^/]+/revisions/[^/]+/reject$")),
    ("POST", re.compile(r"^/api/v1/gatherings/[^/]+/(withdraw|cancel)$")),
    ("POST", re.compile(r"^/api/v1/board/(appeals|mutes)$")),
    ("POST", re.compile(r"^/api/v1/public-cases/[^/]+/withdraw$")),
    # 커플 초대 거절, 둘이 쓰는 사연에서 빠지기, 블라인드 방 나가기
    ("POST", re.compile(r"^/api/v1/couples/[^/]+/decline$")),
    ("POST", re.compile(r"^/api/v1/cases/[^/]+/dual/withdraw$")),
    ("POST", re.compile(r"^/api/v1/blind/leave$")),
    ("POST", re.compile(r"^/api/v1/notifications/read$")),
]
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


class LifecycleMiddleware:
    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        path = request.path
        if path.startswith("/api/") and not ALWAYS_OPEN.match(path):
            p = phase()
            if p in (Phase.ENDED, Phase.PURGE):
                return JsonResponse({"code": "SERVICE_ENDED", "message": "서비스가 종료되었습니다"}, status=410)
            if p == Phase.LOCKED and request.method not in SAFE_METHODS:
                if not any(m == request.method and rx.match(path) for m, rx in LOCK_EXEMPT):
                    return JsonResponse(
                        {"code": "WRITE_LOCKED", "message": "서비스 종료를 앞두고 새 활동이 잠겼어요"}, status=423
                    )
        return self.get_response(request)
