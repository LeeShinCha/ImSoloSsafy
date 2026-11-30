from django.conf import settings
from django.contrib import admin
from django.urls import path

from accounts.views import delete_account
from iamsolossafy.api import api

urlpatterns = [
    path(settings.ADMIN_URL_PATH, admin.site.urls),
    path("api/v1/", api.urls),
    path("account/delete/", delete_account, name="account-delete"),  # Play Console 계정 삭제 URL
]
handler404 = "core.errors.page_not_found"
