"""API 진입점. 각 모듈의 api.py 라우터를 여기서 묶는다 (ADR-006)."""

from ninja import NinjaAPI

from accounts.api import router as accounts_router
from accounts.auth import UserAuth
from ai_content.api import router as ai_content_router
from assessments.api import router as assessments_router
from board.api import router as board_router
from cases.api import router as cases_router
from core.api import router as core_router
from core.errors import install_error_handlers
from crush.api import router as crush_router
from friends.api import router as friends_router
from lifecycle.api import router as lifecycle_router
from matching.api import router as matching_router
from notifications.api import router as notifications_router
from preferences.api import router as preferences_router
from profiles.api import router as profiles_router
from safety.api import router as safety_router
from stats.api import router as stats_router

api = NinjaAPI(
    title="나는 쏠로싸피 API",
    version="1.0.0",
    urls_namespace="api-v1",
    auth=UserAuth(),  # 기본은 로그인 필요. 공개 엔드포인트만 auth=None
)
install_error_handlers(api)

api.add_router("", core_router)
api.add_router("", accounts_router)
api.add_router("", profiles_router)
api.add_router("", safety_router)
api.add_router("", assessments_router)
api.add_router("", preferences_router)
api.add_router("", matching_router)
api.add_router("", crush_router)
api.add_router("", stats_router)
api.add_router("", ai_content_router)
api.add_router("", notifications_router)
api.add_router("", lifecycle_router)
# 구현점 2·3·4
api.add_router("", friends_router)
api.add_router("", cases_router)
api.add_router("", board_router)
