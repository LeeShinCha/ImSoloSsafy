"""AI 사전 생성 콘텐츠 (ADR-009, T-21·T-22). 운영 서버는 LLM을 부르지 않는다.

흐름: export_inputs → Colab 노트북(ml/notebooks) → 결과 JSON → import_batch(PENDING) → 관리자 검수 → APPROVED만 노출.
"""

import json
import re
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from django.db import transaction
from django.utils import timezone

from ai_content.models import CompatReport, ContentBatch, ManualFragment, UserManual
from assessments import selectors as assessments
from assessments.constants import LOVE_TYPE_LABELS, LOVE_TYPES, VALUE_TYPES
from core.audit import audit
from core.errors import ApiError, NotFound
from matching import selectors as matching

MANUAL_SECTIONS: dict[str, str] = {
    "SUMMARY": "한 줄 요약",
    "DO": "이렇게 해 주면 좋아요",
    "DONT": "이것만은 피해 주세요",
    "DATE_TIP": "데이트 팁",
}
DEFAULT_MANUAL: dict[str, str] = {
    "SUMMARY": "아직 이 유형의 설명서가 준비 중이에요. 테스트 결과를 바탕으로 곧 채워집니다.",
    "DO": "상대가 고마움을 느끼는 순간을 물어보고 기억해 두세요.",
    "DONT": "서로의 속도를 비교하지 마세요.",
    "DATE_TIP": "부담 없는 짧은 산책부터 시작해 보세요.",
}
KINDS = ("MANUAL_FRAGMENT", "COMPAT_REPORT")

# 상업 이용이 안 되는 라이선스 (CC BY-NC 등). 표시 문자열에 NC / non-commercial / research-only가 있으면 거부.
_NC = re.compile(r"(\bNC\b|-NC\b|NON[-_ ]?COMMERCIAL|RESEARCH[-_ ]?ONLY)", re.IGNORECASE)


def is_commercial_ok(license_name: str) -> bool:
    return bool(license_name.strip()) and not _NC.search(license_name)


def manual_type_key(love_type: str | None, value_type: str | None) -> str | None:
    if love_type is None or value_type is None:
        return None
    return f"LL:{love_type}|V:{value_type}"


def _parse(raw: bytes | str) -> dict[str, Any]:
    try:
        data = json.loads(raw)
    except (ValueError, UnicodeDecodeError):
        raise ApiError("INVALID_BATCH", "JSON 형식이 아닙니다", status=422) from None
    if not isinstance(data, dict):
        raise ApiError("INVALID_BATCH", "최상위는 객체여야 합니다", status=422)
    for key in ("kind", "model_name", "model_license", "prompt_version", "generated_at", "items"):
        if key not in data:
            raise ApiError("INVALID_BATCH", f"{key}가 없습니다", status=422)
    if data["kind"] not in KINDS:
        raise ApiError("INVALID_BATCH", "kind가 올바르지 않습니다", status=422)
    if not isinstance(data["items"], list) or not data["items"]:
        raise ApiError("INVALID_BATCH", "items가 비었습니다", status=422)
    return data


class AIContentService:
    @staticmethod
    def export_inputs(kind: str) -> dict[str, Any]:
        """Colab 입력. 개인정보 없음: 사용설명서는 유형 조합만, 궁합 리포트는 match_id·점수·유형만."""
        if kind == "MANUAL_FRAGMENT":
            return {
                "kind": kind,
                "sections": MANUAL_SECTIONS,
                "items": [
                    {
                        "type_key": manual_type_key(lt, vt),
                        "love_language": LOVE_TYPE_LABELS[lt],
                        "value_type": VALUE_TYPES[vt],
                    }
                    for lt in LOVE_TYPES.values()
                    for vt in VALUE_TYPES
                ],
            }
        if kind == "COMPAT_REPORT":
            done = set(CompatReport.objects.values_list("match_id", flat=True))
            items = []
            for pair in matching.matches_without_report(done):
                vec = assessments.vectors([pair.user_a_id, pair.user_b_id])
                sides = []
                for uid in (pair.user_a_id, pair.user_b_id):
                    v = vec.get(uid)
                    sides.append(
                        {"love_language": v.love_type if v else None, "value_type": v.value_type if v else None}
                    )
                items.append(
                    {
                        "match_id": pair.id,
                        "score": matching.pair_score(pair.user_a_id, pair.user_b_id),
                        "a": sides[0],
                        "b": sides[1],
                    }
                )
            return {"kind": kind, "items": items}
        raise ApiError("VALIDATION_ERROR", "kind가 올바르지 않습니다", status=422)

    @staticmethod
    def import_batch(raw: bytes | str, uploaded_by: UUID | None) -> ContentBatch:
        """결과 JSON을 PENDING으로 넣는다. 비상업(NC) 라이선스 모델의 결과는 거부한다."""
        data = _parse(raw)
        if not is_commercial_ok(str(data["model_license"])):
            raise ApiError("LICENSE_REJECTED", "상업 이용이 허용되지 않는 모델의 결과입니다", status=422)
        try:
            generated_at = datetime.fromisoformat(str(data["generated_at"]))
        except ValueError:
            raise ApiError("INVALID_BATCH", "generated_at 형식이 올바르지 않습니다", status=422) from None
        if timezone.is_naive(generated_at):
            generated_at = timezone.make_aware(generated_at, UTC)
        with transaction.atomic():
            batch = ContentBatch.objects.create(
                kind=data["kind"],
                model_name=str(data["model_name"])[:100],
                model_license=str(data["model_license"])[:50],
                prompt_version=str(data["prompt_version"])[:20],
                generated_at=generated_at,
                uploaded_by=uploaded_by,
            )
            if data["kind"] == "MANUAL_FRAGMENT":
                rows = []
                for it in data["items"]:
                    if it.get("section") not in MANUAL_SECTIONS or not str(it.get("body", "")).strip():
                        raise ApiError("INVALID_BATCH", "section 또는 body가 올바르지 않습니다", status=422)
                    rows.append(
                        ManualFragment(
                            batch=batch,
                            type_key=str(it["type_key"])[:60],
                            section=it["section"],
                            body=str(it["body"]).strip(),
                        )
                    )
                ManualFragment.objects.bulk_create(rows)
            else:
                for it in data["items"]:
                    body = str(it.get("body", "")).strip()
                    if not isinstance(it.get("match_id"), int) or not body:
                        raise ApiError("INVALID_BATCH", "match_id 또는 body가 올바르지 않습니다", status=422)
                    # 이미 승인된 리포트는 덮지 않는다. 사라진 매치는 건너뛴다.
                    if CompatReport.objects.filter(match_id=it["match_id"], review_status="APPROVED").exists():
                        continue
                    if not matching.match_exists(it["match_id"]):
                        continue
                    CompatReport.objects.update_or_create(
                        match_id=it["match_id"], defaults={"batch": batch, "body": body, "review_status": "PENDING"}
                    )
            audit(uploaded_by, "IMPORT_AI_BATCH", "content_batch", batch.id)
        return batch

    @staticmethod
    def review_fragment(fragment_id: int, approve: bool, staff_id: UUID | None) -> None:
        ManualFragment.objects.filter(id=fragment_id).update(
            review_status="APPROVED" if approve else "REJECTED", reviewed_by=staff_id
        )
        audit(staff_id, "REVIEW_FRAGMENT", "manual_fragment", fragment_id)

    @staticmethod
    def review_report(match_id: int, approve: bool, staff_id: UUID | None) -> None:
        with transaction.atomic():
            CompatReport.objects.filter(match_id=match_id).update(review_status="APPROVED" if approve else "REJECTED")
            audit(staff_id, "REVIEW_COMPAT_REPORT", "compat_report", match_id)
            if approve:
                matching.notify_report_ready(match_id)

    @staticmethod
    def manual_for(user_id: UUID) -> dict[str, Any]:
        """내가 고친 문단 → 내 유형 키의 APPROVED 문단 → 기본 문구 순서 (PENDING·REJECTED는 절대 안 나감)."""
        love_type, value_type = assessments.type_key(user_id)
        key = manual_type_key(love_type, value_type)
        approved: dict[str, str] = {}
        if key is not None:
            for section, body in (
                ManualFragment.objects.filter(type_key=key, review_status="APPROVED")
                .order_by("section", "-batch_id")
                .values_list("section", "body")
            ):
                approved.setdefault(section, body)
        mine = UserManual.objects.filter(user_id=user_id).values_list("sections", flat=True).first() or {}
        sections = [
            {
                "section": s,
                "title": t,
                "body": mine.get(s) or approved.get(s, DEFAULT_MANUAL[s]),
                "is_default": s not in approved and s not in mine,
                "is_edited": s in mine,
            }
            for s, t in MANUAL_SECTIONS.items()
        ]
        return {"type_key": key, "love_language_type": love_type, "value_type": value_type, "sections": sections}

    @staticmethod
    def edit_manual(user_id: UUID, section: str, body: str) -> None:
        """문단 하나를 내 말로 바꾼다. 비우면 원래 문구로 돌아간다."""
        if section not in MANUAL_SECTIONS:
            raise ApiError("VALIDATION_ERROR", "없는 문단입니다", status=422)
        with transaction.atomic():
            row = UserManual.objects.select_for_update().filter(user_id=user_id).first()
            sections = dict(row.sections) if row else {}
            sections.pop(section, None)
            if text := body.strip():
                sections[section] = text
            if sections:
                UserManual.objects.update_or_create(
                    user_id=user_id, defaults={"sections": sections, "updated_at": timezone.now()}
                )
            else:
                UserManual.objects.filter(user_id=user_id).delete()

    @staticmethod
    def report_for(match_id: int, user_id: UUID) -> dict[str, Any]:
        """매치 당사자 둘만, ACTIVE일 때만. 요약은 바로 보이고, AI 설명은 승인 전이면 preparing."""
        pair = matching.active_match(match_id, user_id)
        if pair is None:
            raise NotFound("MATCH_NOT_FOUND", "매치를 찾을 수 없습니다")
        partner = pair.user_b_id if pair.user_a_id == user_id else pair.user_a_id
        report = CompatReport.objects.filter(match_id=match_id, review_status="APPROVED").first()
        return {
            "match_id": match_id,
            "status": "ready" if report else "preparing",
            "body": report.body if report else None,
            **matching.pair_summary(user_id, partner),
            "my_love_type": assessments.type_key(user_id)[0],
            "partner_love_type": assessments.type_key(partner)[0],
        }
