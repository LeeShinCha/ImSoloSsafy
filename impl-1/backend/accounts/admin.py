from typing import Any

from django import forms
from django.contrib import admin, messages
from django.http import HttpRequest, HttpResponse, HttpResponseRedirect
from django.template.response import TemplateResponse
from django.urls import URLPattern, path, reverse

from accounts.models import RosterEntry
from accounts.services import RosterImportError, RosterService


class RosterUploadForm(forms.Form):
    file = forms.FileField(label="명단 CSV", help_text="머리글: email,real_name,campus,class_group,generation")


@admin.register(RosterEntry)
class RosterEntryAdmin(admin.ModelAdmin):
    # 목록에는 이메일·실명을 보이지 않는다 (T-24). 상세 화면에서만 본다.
    list_display = ("id", "campus", "class_group", "generation", "imported_at")
    list_filter = ("campus", "generation")
    change_list_template = "admin/accounts/rosterentry/change_list.html"

    def get_urls(self) -> list[URLPattern]:
        custom = [
            path("upload/", self.admin_site.admin_view(self.upload_view), name="accounts_rosterentry_upload"),
        ]
        return custom + super().get_urls()

    def upload_view(self, request: HttpRequest) -> HttpResponse:
        if not self.has_add_permission(request):
            return HttpResponseRedirect(reverse("admin:index"))
        result = None
        form = RosterUploadForm(request.POST or None, request.FILES or None)
        if request.method == "POST" and form.is_valid():
            try:
                result = RosterService.import_csv(form.cleaned_data["file"], actor=request.user.pk)
            except RosterImportError as exc:
                messages.error(request, str(exc))
            else:
                level = messages.WARNING if result.errors else messages.SUCCESS
                messages.add_message(request, level, f"명단 업로드 완료: {result.summary}")
        context: dict[str, Any] = {
            **self.admin_site.each_context(request),
            "opts": self.model._meta,
            "title": "SSAFY 명단 업로드",
            "form": form,
            "result": result,
        }
        return TemplateResponse(request, "admin/accounts/rosterentry/upload.html", context)
