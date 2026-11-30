from django.conf import settings
from django.contrib import admin
from django.urls import path

from iamsolossafy.api import api

urlpatterns = [
    path(settings.ADMIN_URL_PATH, admin.site.urls),
    path("api/v1/", api.urls),
]
handler404 = "core.errors.page_not_found"
