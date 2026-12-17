from typing import Any

from django import forms
from django.contrib import admin, messages
from django.db.models import QuerySet
from django.http import HttpRequest, HttpResponse, HttpResponseRedirect
from django.template.response import TemplateResponse
from django.urls import URLPattern, path, reverse

from ai_content.models import CompatReport, ContentBatch, ManualFragment
from ai_content.services import AIContentService
from core.errors import ApiError


class BatchUploadForm(forms.Form):
    file = forms.FileField(label="Colab 결과 JSON")


@admin.register(ContentBatch)
class ContentBatchAdmin(admin.ModelAdmin):
    list_display = ("id", "kind", "model_name", "model_license", "prompt_version", "generated_at", "created_at")
    list_filter = ("kind", "model_license")
    change_list_template = "admin/ai_content/contentbatch/change_list.html"

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def get_urls(self) -> list[URLPattern]:
        upload = path("upload/", self.admin_site.admin_view(self.upload_view), name="ai_content_contentbatch_upload")
        return [upload, *super().get_urls()]

    def upload_view(self, request: HttpRequest) -> HttpResponse:
        if not request.user.is_staff:
            return HttpResponseRedirect(reverse("admin:index"))
        form = BatchUploadForm(request.POST or None, request.FILES or None)
        if request.method == "POST" and form.is_valid():
            try:
                batch = AIContentService.import_batch(form.cleaned_data["file"].read(), uploaded_by=request.user.pk)
            except ApiError as exc:
                messages.error(request, f"{exc.code}: {exc.message}")
            else:
                messages.success(request, f"배치 #{batch.id}를 검수 대기(PENDING)로 넣었습니다")
                return HttpResponseRedirect(reverse("admin:ai_content_contentbatch_changelist"))
        context: dict[str, Any] = {
            **self.admin_site.each_context(request),
            "opts": self.model._meta,
            "title": "AI 생성물 업로드",
            "form": form,
        }
        return TemplateResponse(request, "admin/ai_content/contentbatch/upload.html", context)


class _ReviewMixin:
    @admin.action(description="승인 (APPROVED: 사용자에게 노출)")
    def approve(self, request: HttpRequest, queryset: QuerySet[Any]) -> None:
        self._review(request, queryset, True)

    @admin.action(description="반려 (REJECTED)")
    def reject(self, request: HttpRequest, queryset: QuerySet[Any]) -> None:
        self._review(request, queryset, False)

    def _review(self, request: HttpRequest, queryset: QuerySet[Any], approve: bool) -> None:
        raise NotImplementedError


@admin.register(ManualFragment)
class ManualFragmentAdmin(_ReviewMixin, admin.ModelAdmin):
    list_display = ("id", "type_key", "section", "review_status", "batch")
    list_filter = ("review_status", "section")
    search_fields = ("type_key", "body")
    readonly_fields = ("batch", "type_key", "section", "review_status", "reviewed_by")
    actions = ("approve", "reject")

    def _review(self, request: HttpRequest, queryset: QuerySet[Any], approve: bool) -> None:
        for frag in queryset:
            AIContentService.review_fragment(frag.id, approve, request.user.pk)
        messages.success(request, f"{queryset.count()}개 처리")


@admin.register(CompatReport)
class CompatReportAdmin(_ReviewMixin, admin.ModelAdmin):
    list_display = ("match_id", "review_status", "batch", "created_at")
    list_filter = ("review_status",)
    readonly_fields = ("match", "batch", "review_status", "created_at")
    actions = ("approve", "reject")

    def _review(self, request: HttpRequest, queryset: QuerySet[Any], approve: bool) -> None:
        for rep in queryset:
            AIContentService.review_report(rep.match_id, approve, request.user.pk)
        messages.success(request, f"{queryset.count()}개 처리")
