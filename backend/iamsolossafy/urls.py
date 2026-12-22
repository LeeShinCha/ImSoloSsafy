from django.conf import settings
from django.contrib import admin
from django.urls import path

from accounts.views import delete_account
from iamsolossafy.api import api
from safety.board_admin import board_queue

if settings.ADMIN_REQUIRE_2FA:
    from django_otp.admin import OTPAdminSite

    admin.site.__class__ = OTPAdminSite  # 비밀번호 + TOTP 코드가 있어야 관리 화면 로그인

urlpatterns = [
    path(settings.ADMIN_URL_PATH + "board-review/", admin.site.admin_view(board_queue), name="board_queue"),
    path(settings.ADMIN_URL_PATH, admin.site.urls),
    path("api/v1/", api.urls),
    path("account/delete/", delete_account, name="account-delete"),  # Play Console 계정 삭제 URL
]
handler404 = "core.errors.page_not_found"
