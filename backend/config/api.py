from ninja import NinjaAPI

from common.auth import BearerAuth
from common.errors import ApiError, api_error_handler
from board.api import router as board_router
from cases.api import router as cases_router
from common.api import router as common_router
from friends.api import router as friends_router

api = NinjaAPI(title="나는 쏠로싸피 — 구현점 2·3·4", version="0.1.0", auth=BearerAuth())
api.add_exception_handler(ApiError, api_error_handler)
api.add_router("/", common_router)
api.add_router("/", friends_router)
api.add_router("/", board_router)
api.add_router("/", cases_router)


@api.get("/health", auth=None)
def health(request):
    return {"ok": True}
