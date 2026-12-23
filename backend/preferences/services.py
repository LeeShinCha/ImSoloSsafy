"""비공개 이상형 5단계(T1-03), 매칭 설정·참여(T1-04), 절대 양보 불가 문항(T1-07), TOP5.

이 데이터는 본인 API와 추천 계산 말고는 아무도 읽지 않는다.
"""

from dataclasses import dataclass, field
from uuid import UUID

from django.db import IntegrityError, connection, transaction
from django.utils import timezone

from accounts import selectors as accounts
from accounts.services import ConsentService, is_adult
from assessments import selectors as assessments
from core.errors import ApiError, Conflict
from core.hooks import emit
from preferences.models import (
    AGE_MAX,
    AGE_MIN,
    MAX_VALUE_DEALBREAKERS,
    PREFERENCE_LEVELS,
    RANKABLE_FACTORS,
    IdealPreference,
    IdealPriority,
    MatchSettings,
    ValueDealbreaker,
)
from profiles import selectors as profiles

GENDERS = ("MALE", "FEMALE")


def _bad(message: str) -> ApiError:
    return ApiError("VALIDATION_ERROR", message, status=422)


@dataclass
class PreferenceInput:
    factor: str
    value_code: str
    level: str


@dataclass
class MatchSettingsInput:
    mode: str = "TEST_ONLY"
    paused: bool = False
    want_genders: list[str] = field(default_factory=list)
    age_min: int | None = None
    age_max: int | None = None
    match_campuses: list[str] = field(default_factory=list)
    exclude_same_class: bool = True


class PreferenceService:
    @staticmethod
    def set_preferences(user_id: UUID, items: list[PreferenceInput]) -> None:
        """원하는 특성 전체를 바꾼다 (보내지 않은 값은 지움 = 상관없음)."""
        keys = [(i.factor, i.value_code) for i in items]
        if len(keys) != len(set(keys)):
            raise _bad("같은 항목을 두 번 넣었습니다")
        catalog = profiles.trait_catalog()
        for item in items:
            factor = catalog.get(item.factor)
            if factor is None or item.value_code not in factor.codes or item.level not in PREFERENCE_LEVELS:
                raise _bad("없는 특성이나 단계가 있습니다")
        for item in items:
            # 그 요인의 모든 값을 제외하면 아무도 추천되지 않는다
            codes = catalog[item.factor].codes
            if codes == {i.value_code for i in items if i.factor == item.factor and i.level == "EXCLUDE"}:
                raise _bad("한 항목의 모든 값을 제외할 수는 없습니다")
        for kind in sorted({c for i in items if (c := catalog[i.factor].needs_consent)}):
            ConsentService.require(user_id, kind)
        with transaction.atomic():
            accounts.lock_user(user_id)
            IdealPreference.objects.filter(user_id=user_id).delete()
            IdealPreference.objects.bulk_create(
                [
                    IdealPreference(user_id=user_id, factor_id=i.factor, value_code=i.value_code, level=i.level)
                    for i in items
                ]
            )
            emit("RECOMPUTE_NEEDED", user_id)

    @staticmethod
    def set_priorities(user_id: UUID, factors: list[str]) -> None:
        """이상형 우선순위. 4개 항목을 모두 순서대로 주거나, 빈 목록으로 지운다(기본 가중치)."""
        if len(factors) != len(set(factors)):
            raise ApiError("DUPLICATE_FACTOR", "우선순위에 같은 항목이 두 번 있습니다", status=400)
        if set(factors) - set(RANKABLE_FACTORS):
            raise _bad("알 수 없는 항목이 있습니다")
        if factors and len(factors) != len(RANKABLE_FACTORS):
            raise _bad(f"{len(RANKABLE_FACTORS)}개 항목을 모두 순서대로 골라 주세요")
        with transaction.atomic():
            IdealPriority.objects.filter(user_id=user_id).delete()
            IdealPriority.objects.bulk_create(
                [IdealPriority(user_id=user_id, rank=i, factor=f) for i, f in enumerate(factors, start=1)]
            )
            emit("RECOMPUTE_NEEDED", user_id)

    @staticmethod
    def set_dealbreakers(user_id: UUID, question_ids: list[int]) -> list[int]:
        """절대 양보 불가 문항 전체를 바꾼다 (빈 목록이면 모두 해제). 최대 5개, 지금 답해 둔 활성 문항만."""
        if len(question_ids) != len(set(question_ids)):
            raise _bad("같은 문항을 두 번 넣었습니다")
        if len(question_ids) > MAX_VALUE_DEALBREAKERS:
            raise Conflict("DEALBREAKER_LIMIT", f"절대 양보 불가는 {MAX_VALUE_DEALBREAKERS}개까지 고를 수 있어요")
        wanted = sorted(question_ids)
        try:
            with transaction.atomic():
                accounts.lock_user(user_id)  # 같은 사용자의 동시 요청을 줄 세운 뒤 검사한다
                answered = set(assessments.my_value_answers(user_id)) & set(assessments.value_question_ids())
                if set(wanted) - answered:
                    raise ApiError("DEALBREAKER_NOT_ANSWERED", "답한 가치관 문항만 고를 수 있어요", status=422)
                current = sorted(ValueDealbreaker.objects.filter(user_id=user_id).values_list("question_id", flat=True))
                if current == wanted:
                    return wanted  # 바뀐 것이 없으면 재계산도 요청하지 않는다
                ValueDealbreaker.objects.filter(user_id=user_id).delete()
                ValueDealbreaker.objects.bulk_create([ValueDealbreaker(user_id=user_id, question_id=q) for q in wanted])
                emit("RECOMPUTE_NEEDED", user_id)
        except IntegrityError as exc:  # 마지막 안전장치: DB 트리거가 막은 경우
            if "DEALBREAKER_LIMIT" in str(exc):
                raise Conflict("DEALBREAKER_LIMIT", "절대 양보 불가는 5개까지 고를 수 있어요") from None
            if "DEALBREAKER_NOT_ANSWERED" in str(exc):
                raise ApiError("DEALBREAKER_NOT_ANSWERED", "답한 가치관 문항만 고를 수 있어요", status=422) from None
            raise
        return wanted


def _is_couple(user_id: UUID) -> bool:
    """커플 연결이 확정됐거나 내 정보에서 커플을 골랐나. 계정 행을 잠근 뒤 부른다 (연결 확정과 줄 세움)."""
    from friends.blind import relationship  # friends.blind 가 이 파일을 쓰므로 여기서 불러온다

    with connection.cursor() as cur:
        return bool(relationship(cur, user_id) == "COUPLE")


def _request_recompute(user_id: UUID) -> None:
    """커밋 뒤의 재계산 요청. 계정 행부터 잡는다: 요청 행을 먼저 넣으면 계정 행을 잠근 저장(save 등)과 교착한다."""
    with transaction.atomic(), connection.cursor() as cur:
        cur.execute("SELECT 1 FROM app_user WHERE id = %s FOR KEY SHARE", [user_id])
        if cur.fetchone():  # 그 사이 탈퇴했으면 할 일이 없다
            emit("RECOMPUTE_NEEDED", user_id)


class MatchSettingsService:
    @staticmethod
    def missing(user_id: UUID, want_genders: list[str]) -> list[str]:
        """매칭 참여에 아직 필요한 것. 추천 기본 조건 외에 가입 이후 작성하는 특성과 가치관을 확인한다."""
        out = []
        birth_year = accounts.birth_years([user_id]).get(user_id)
        if birth_year is None or not is_adult(birth_year):
            out.append("ADULT")
        if not accounts.has_consent(user_id, "DATING_ADULT"):
            out.append("DATING_ADULT_CONSENT")
        if not want_genders:
            out.append("WANT_GENDERS")
        out += profiles.missing_for_matching(user_id)
        if not (profiles.my_traits(user_id).keys() - {"SMOKING", "DRINKING"}):
            out.append("TRAIT_EXTRA")
        if not assessments.has_all_value_answers(user_id):
            out.append("VALUES")
        if assessments.love_result(user_id) is None:
            out.append("LOVE_LANGUAGE")
        return out

    @staticmethod
    def save(user_id: UUID, data: MatchSettingsInput) -> MatchSettings:
        if data.mode not in ("TEST_ONLY", "MATCHING"):
            raise _bad("mode는 TEST_ONLY 또는 MATCHING입니다")
        genders = sorted(set(data.want_genders))
        if set(genders) - set(GENDERS):
            raise _bad("희망 성별 값이 올바르지 않습니다")
        for age in (data.age_min, data.age_max):
            if age is not None and not AGE_MIN <= age <= AGE_MAX:
                raise _bad(f"나이는 {AGE_MIN}~{AGE_MAX}세로 정해 주세요")
        if data.age_min is not None and data.age_max is not None and data.age_min > data.age_max:
            raise _bad("최소 나이가 최대 나이보다 클 수 없습니다")
        campuses = sorted({c.strip().upper() for c in data.match_campuses if c.strip()})
        if set(campuses) - accounts.known_campuses():
            raise _bad("없는 캠퍼스가 있습니다")
        with transaction.atomic():
            accounts.lock_user(user_id)
            if data.mode == "MATCHING" and _is_couple(user_id):
                raise Conflict("COUPLE_CANNOT_MATCH", "커플로 되어 있으면 연애 추천에 참여할 수 없어요")
            if data.mode == "MATCHING" and (missing := MatchSettingsService.missing(user_id, genders)):
                raise Conflict("MATCHING_NOT_READY", "매칭에 참여하려면 아직 필요한 항목이 있어요", missing=missing)
            old = MatchSettings.objects.filter(user_id=user_id).first()
            joined = old.opted_in_at if old and old.mode == "MATCHING" else timezone.now()
            settings, _ = MatchSettings.objects.update_or_create(
                user_id=user_id,
                defaults={
                    "mode": data.mode,
                    "paused": data.paused,
                    "want_genders": genders,
                    "age_min": data.age_min,
                    "age_max": data.age_max,
                    "match_campuses": campuses,
                    "exclude_same_class": data.exclude_same_class,
                    "opted_in_at": joined if data.mode == "MATCHING" else None,
                    "updated_at": timezone.now(),
                },
            )
            emit("RECOMPUTE_NEEDED", user_id)
        return settings

    @staticmethod
    def leave(user_id: UUID) -> None:
        """매칭 참여 끄기 (D-7 잠금 중에도 가능). 바로 추천에서 빠지고 이미 된 매칭은 유지된다."""
        with transaction.atomic():
            n = MatchSettings.objects.filter(user_id=user_id, mode="MATCHING").update(
                mode="TEST_ONLY", opted_in_at=None, updated_at=timezone.now()
            )
            if n:
                # 커밋 뒤에 요청한다: 계정 행을 쥔 채(커플 선택·확정) 재계산 워커가 쥔 요청 행을 기다리면 교착한다.
                # 추천에서는 커밋과 함께 빠진다 (dating_eligible 이 mode 를 본다)
                transaction.on_commit(lambda: _request_recompute(user_id), robust=True)


def on_consent_withdrawn(user_id: UUID, kind: str) -> None:
    if kind == "DATING_ADULT":
        MatchSettingsService.leave(user_id)
        return
    factors = [f.code for f in profiles.trait_catalog().values() if f.needs_consent == kind]
    if factors and IdealPreference.objects.filter(user_id=user_id, factor_id__in=factors).delete()[0]:
        emit("RECOMPUTE_NEEDED", user_id)
