"""API 진입점. 각 모듈의 api.py 라우터를 여기서 묶는다 (ADR-006)."""

from ninja import NinjaAPI

from accounts.api import router as accounts_router
from accounts.auth import UserAuth
from core.api import router as core_router
from core.errors import install_error_handlers
from profiles.api import router as profiles_router
from safety.api import router as safety_router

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
