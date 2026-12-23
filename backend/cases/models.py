"""구현점 3 테이블 (sql/30_impl3.sql). 테이블·트리거·함수는 RunSQL이 만든다 → managed = False.

다른 모듈의 models를 import하지 않는다는 팀 규칙에 따라 common.models 의 AppUser만 FK 대상으로 쓴다.
"""

from django.db import models

from common.models import AppUser

CASE_STATUSES = ("RECEIVED", "QUESTIONING", "READY", "ANALYZING", "COMPLETED", "DEFERRED", "FAILED", "SAFETY_REDIRECT")
TOPICS = (
    "PRIOR_AGREEMENT", "ACTUAL_BEHAVIOR", "REPETITION", "PARTNER_EXPLANATION",
    "CONTEXT", "FACT_VS_INTERPRETATION", "RISK",
)
SAFETY_KINDS = ("VIOLENCE", "THREAT", "STALKING", "COERCION", "SELF_HARM", "MINOR", "SEXUAL_VIOLENCE")
VOTE_CHOICES = ("A_MORE", "B_MORE", "BOTH", "UNSURE")


class Persona(models.Model):
    code = models.CharField(max_length=20, primary_key=True)
    display_name = models.CharField(max_length=30, unique=True)
    reference_note = models.CharField(max_length=200, null=True)  # 내부용. API에 내보내지 않는다
    rubric = models.JSONField(default=dict)
    prompt_version = models.CharField(max_length=20)
    sort_order = models.SmallIntegerField(default=0)

    class Meta:
        managed = False
        db_table = "persona"
        ordering = ["sort_order"]


class RelationCase(models.Model):
    id = models.BigAutoField(primary_key=True)
    author = models.ForeignKey(AppUser, on_delete=models.DO_NOTHING, related_name="+")
    mode = models.CharField(max_length=5, default="SOLO")
    headcount = models.SmallIntegerField(default=2)  # U16: 사연에 나오는 사람 수 (2~10, DUAL 은 2)
    title = models.CharField(max_length=100)
    relationship_note = models.CharField(max_length=100, null=True)
    status = models.CharField(max_length=15, default="RECEIVED")
    question_count = models.SmallIntegerField(default=0)  # 트리거가 유지
    token_budget = models.IntegerField(default=12000)
    tokens_used = models.IntegerField(default=0)
    run_gen = models.IntegerField(default=0)  # U5: 재시도마다 +1 (낡은 job 거르기)
    question_end_reason = models.CharField(max_length=20, null=True)  # DONE_BY_MODEL | LIMIT | SKIPPED | DUPLICATE_TOPIC
    question_end_detail = models.CharField(max_length=20, null=True)  # U7: SERVER_EARLY_STOP | MODEL_DONE | FINAL_CHECK_DONE | FINAL_CHECK_NO_NEW | NO_QUESTIONS | LIMIT | SKIPPED | DUPLICATE_TOPIC
    fail_step = models.CharField(max_length=12, null=True)
    fail_code = models.CharField(max_length=40, null=True)
    coaching_state = models.CharField(max_length=15, null=True)  # PENDING | READY | NONE_APPROVED | FAILED
    coaching_code = models.CharField(max_length=40, null=True)
    input_ver = models.IntegerField(default=0)  # U6: 사용자 글이 새로 들어올 때마다 +1 (접수 1, 답변 +1)
    public_summary_requests = models.IntegerField(default=0)  # U6: 공개 요약 생성 요청 수 (호출 전에 자리를 잡는다)
    safety_ver = models.IntegerField(default=0)  # U6: 모델 안전 검사가 확인한 마지막 input_ver (<= input_ver)
    dual_ended_at = models.DateTimeField(null=True)  # U10: DUAL 비교 종료 시각 (사유·주체는 남기지 않는다)
    dual_calls = models.IntegerField(default=0)  # U11: DUAL 모델 호출 시도 수 (재시도 포함, 상한은 llm/ledger.DUAL_ATTEMPT_CAP)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        managed = False
        db_table = "relation_case"


class CaseDailyCount(models.Model):  # 하루 접수 카운터. 트리거만 쓴다
    pk = models.CompositePrimaryKey("user", "day")
    user = models.ForeignKey(AppUser, on_delete=models.DO_NOTHING, related_name="+")
    day = models.DateField()
    n = models.IntegerField(default=0)

    class Meta:
        managed = False
        db_table = "case_daily_count"


class CaseStatement(models.Model):
    pk = models.CompositePrimaryKey("case", "side")
    case = models.ForeignKey(RelationCase, on_delete=models.DO_NOTHING, related_name="statements")
    side = models.CharField(max_length=1)
    event = models.CharField(max_length=3000)
    own_view = models.CharField(max_length=2000, null=True)
    partner_view = models.CharField(max_length=2000, null=True)
    background = models.CharField(max_length=2000, null=True)
    question = models.CharField(max_length=500, null=True)
    author = models.ForeignKey(AppUser, null=True, on_delete=models.DO_NOTHING, related_name="+")  # U10: B 진술의 작성자 (계정 삭제 시 CASCADE)

    class Meta:
        managed = False
        db_table = "case_statement"


class CaseParticipant(models.Model):
    pk = models.CompositePrimaryKey("case", "user")
    case = models.ForeignKey(RelationCase, on_delete=models.DO_NOTHING, related_name="+")
    user = models.ForeignKey(AppUser, on_delete=models.DO_NOTHING, related_name="+")
    side = models.CharField(max_length=1)
    status = models.CharField(max_length=10, default="INVITED")
    created_at = models.DateTimeField(auto_now_add=True)
    link_confirmed_at = models.DateTimeField(null=True)  # U10: A 가 이 참여자를 최종 확인한 시각
    confirm_digest = models.CharField(max_length=64, null=True)  # U10: B 의 일회용 연결 확인값의 검증값 (U11 부터 용도 키 HMAC. 확인되면 지운다)
    confirm_issue = models.SmallIntegerField(default=1)  # U11: 확인값 발급 순번 (갱신하면 +1, 이전 값은 즉시 무효)
    confirm_issued_at = models.DateTimeField(null=True)  # U11: 발급 시각 (유효기간 계산)
    confirm_key_ver = models.SmallIntegerField(default=0)  # U11: 발급에 쓴 키 버전 (0 = 옛 방식, 갱신 필요)
    confirm_wrong = models.SmallIntegerField(default=0)  # U11: 이 발급의 누적 오답 수 (상한이면 B 가 갱신해야 한다)

    class Meta:
        managed = False
        db_table = "case_participant"


class CaseTurn(models.Model):
    pk = models.CompositePrimaryKey("case", "seq")
    case = models.ForeignKey(RelationCase, on_delete=models.DO_NOTHING, related_name="turns")
    seq = models.SmallIntegerField()
    side = models.CharField(max_length=1, default="A")
    topic = models.CharField(max_length=25)
    question = models.CharField(max_length=500)
    answer = models.CharField(max_length=2000, null=True)
    answer_unknown = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        managed = False
        db_table = "case_turn"


class CaseExtraction(models.Model):
    case = models.OneToOneField(RelationCase, primary_key=True, on_delete=models.DO_NOTHING, related_name="+")
    body = models.JSONField()
    prompt_version = models.CharField(max_length=20, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        managed = False
        db_table = "case_extraction"


class CaseSafetyFlag(models.Model):
    id = models.BigAutoField(primary_key=True)
    case = models.ForeignKey(RelationCase, on_delete=models.DO_NOTHING, related_name="safety_flags")
    kind = models.CharField(max_length=20)
    detected_by = models.CharField(max_length=10)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        managed = False
        db_table = "case_safety_flag"


class LlmRun(models.Model):  # 메타만. 프롬프트·응답 원문 필드를 만들지 않는다
    id = models.BigAutoField(primary_key=True)
    case = models.ForeignKey(RelationCase, on_delete=models.DO_NOTHING, related_name="+")
    purpose = models.CharField(max_length=30)
    model_name = models.CharField(max_length=60)
    prompt_version = models.CharField(max_length=20)
    input_tokens = models.IntegerField(default=0)
    output_tokens = models.IntegerField(default=0)
    status = models.CharField(max_length=15)
    latency_ms = models.IntegerField(null=True)
    error_detail = models.CharField(max_length=10, null=True)  # SCHEMA_ERROR 의 내부 원인 (TRUNCATED/EMPTY/JSON/SCHEMA/COPY). NULL = 옛 행·원인 미상
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        managed = False
        db_table = "llm_run"


class CaseVerdict(models.Model):
    case = models.OneToOneField(RelationCase, primary_key=True, on_delete=models.DO_NOTHING, related_name="verdict")
    result = models.CharField(max_length=10)
    responsibility_a = models.SmallIntegerField(null=True)
    responsibility_b = models.SmallIntegerField(null=True)
    trash_a = models.SmallIntegerField(null=True)
    trash_b = models.SmallIntegerField(null=True)
    grounds = models.JSONField(default=list)
    limits = models.TextField()
    areas = models.JSONField(default=list)  # U5: 평가 영역별 판단 가능 여부
    self_ground_idx = models.JSONField(default=list)  # U14: 작성자(A) 행동 점수의 근거 번호
    rubric_version = models.CharField(max_length=20, null=True)
    responsibility_others = models.SmallIntegerField(default=0)  # U16: 제3자 몫의 합 (A + B + others = 100)
    others = models.JSONField(default=list)  # U16: 제3자별 [{label, who, role, percent}]
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        managed = False
        db_table = "case_verdict"


class CaseAnalysis(models.Model):
    pk = models.CompositePrimaryKey("case", "persona")
    case = models.ForeignKey(RelationCase, on_delete=models.DO_NOTHING, related_name="analyses")
    persona = models.ForeignKey(Persona, on_delete=models.DO_NOTHING, db_column="persona_code", related_name="+")
    body = models.JSONField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        managed = False
        db_table = "case_analysis"


class PublicCase(models.Model):
    id = models.BigAutoField(primary_key=True)
    case = models.OneToOneField(RelationCase, on_delete=models.DO_NOTHING, related_name="public")
    summary = models.CharField(max_length=2000)
    content_version = models.IntegerField(default=1)
    consented_at = models.DateTimeField(null=True)  # 작성자의 명시적 공개 동의. 서비스가 공개 신청 때 채운다
    status = models.CharField(max_length=10, default="DRAFT")
    reviewed_by = models.UUIDField(null=True)
    reviewed_version = models.IntegerField(null=True)
    reviewed_at = models.DateTimeField(null=True)
    published_at = models.DateTimeField(null=True)
    vote_closes_at = models.DateTimeField(null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        managed = False
        db_table = "public_case"


class CaseVote(models.Model):
    pk = models.CompositePrimaryKey("public_case", "voter")
    public_case = models.ForeignKey(PublicCase, on_delete=models.DO_NOTHING, related_name="votes")
    voter = models.ForeignKey(AppUser, on_delete=models.DO_NOTHING, related_name="+")
    choice = models.CharField(max_length=10)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        managed = False
        db_table = "case_vote"


class CoachingTemplate(models.Model):
    behavior = models.CharField(max_length=30, primary_key=True)
    label = models.CharField(max_length=30, unique=True)
    steps = models.JSONField(default=list)
    status = models.CharField(max_length=10, default="DRAFT")
    batch_id = models.BigIntegerField(null=True)
    reviewed_by = models.UUIDField(null=True)
    reviewed_at = models.DateTimeField(null=True)
    sort_order = models.SmallIntegerField(default=0)

    class Meta:
        managed = False
        db_table = "coaching_template"
        ordering = ["sort_order"]


class CoachingPlan(models.Model):
    id = models.BigAutoField(primary_key=True)
    case = models.ForeignKey(RelationCase, on_delete=models.DO_NOTHING, related_name="+")
    user = models.ForeignKey(AppUser, on_delete=models.DO_NOTHING, related_name="+")
    behavior = models.ForeignKey(CoachingTemplate, on_delete=models.DO_NOTHING, db_column="behavior", related_name="+")
    status = models.CharField(max_length=10, default="ACTIVE")
    personalized_note = models.CharField(max_length=500, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        managed = False
        db_table = "coaching_plan"


class CoachingCheck(models.Model):
    pk = models.CompositePrimaryKey("plan", "step_idx")
    plan = models.ForeignKey(CoachingPlan, on_delete=models.DO_NOTHING, related_name="checks")
    step_idx = models.SmallIntegerField()
    step_text = models.CharField(max_length=300)
    done_at = models.DateTimeField(null=True)

    class Meta:
        managed = False
        db_table = "coaching_check"


class CoupleLink(models.Model):
    id = models.BigAutoField(primary_key=True)
    user_a = models.ForeignKey(AppUser, on_delete=models.DO_NOTHING, db_column="user_a", related_name="+")
    user_b = models.ForeignKey(AppUser, on_delete=models.DO_NOTHING, db_column="user_b", related_name="+")
    status = models.CharField(max_length=10, default="PENDING")
    created_at = models.DateTimeField(auto_now_add=True)
    responded_at = models.DateTimeField(null=True)
    ended_at = models.DateTimeField(null=True)
    a_notice_ver = models.CharField(max_length=20, null=True)  # U13: 양쪽의 커플 고지 버전·동의 시각 (기존 행은 NULL: 소급 동의 없음)
    a_consented_at = models.DateTimeField(null=True)
    b_notice_ver = models.CharField(max_length=20, null=True)
    b_consented_at = models.DateTimeField(null=True)
    confirm_digest = models.CharField(max_length=64, null=True)  # U13: B 가 받은 일회용 확인값의 HMAC 검증값 (활성화·종료되면 NULL)
    confirm_key_ver = models.SmallIntegerField(null=True)
    confirm_wrong = models.SmallIntegerField(default=0)
    confirm_expires_at = models.DateTimeField(null=True)

    class Meta:
        managed = False
        db_table = "couple_link"


class CoupleInvite(models.Model):  # U13: 커플 초대 코드의 HMAC 검증값만 둔다 (코드 원문 없음)
    id = models.BigAutoField(primary_key=True)
    inviter = models.ForeignKey(AppUser, on_delete=models.DO_NOTHING, related_name="+")
    token_digest = models.CharField(max_length=64, null=True, unique=True)
    key_ver = models.SmallIntegerField()
    notice_ver = models.CharField(max_length=20)
    consented_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    consumed_at = models.DateTimeField(null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        managed = False
        db_table = "couple_invite"


class CoupleShare(models.Model):
    id = models.BigAutoField(primary_key=True)
    link = models.ForeignKey(CoupleLink, on_delete=models.DO_NOTHING, related_name="+")
    owner = models.ForeignKey(AppUser, on_delete=models.DO_NOTHING, related_name="+")
    case = models.ForeignKey(RelationCase, on_delete=models.DO_NOTHING, related_name="+")
    item = models.CharField(max_length=10)
    status = models.CharField(max_length=10, default="PENDING")
    decided_at = models.DateTimeField(null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    approval_digest = models.CharField(max_length=64, null=True)  # U13: 소유자가 본 미리보기를 묶는 HMAC (원본·표시 내용·동의가 달라지면 맞지 않는다). 불변

    class Meta:
        managed = False
        db_table = "couple_share"


class CaseParticipationRecord(models.Model):  # U13 #58: B 의 DUAL 참여 최소 기록. 사연이 지워지면 case 가 NULL(종료). A 식별자·사유는 두지 않는다
    id = models.UUIDField(primary_key=True)
    user = models.ForeignKey(AppUser, on_delete=models.DO_NOTHING, related_name="+")
    case = models.OneToOneField(RelationCase, null=True, on_delete=models.DO_NOTHING, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    ended_at = models.DateTimeField(null=True)

    class Meta:
        managed = False
        db_table = "case_participation_record"


class CoupleAnswer(models.Model):
    id = models.BigAutoField(primary_key=True)
    link = models.ForeignKey(CoupleLink, on_delete=models.DO_NOTHING, related_name="+")
    user = models.ForeignKey(AppUser, on_delete=models.DO_NOTHING, related_name="+")
    question_code = models.CharField(max_length=30)
    body = models.CharField(max_length=1000)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        managed = False
        db_table = "couple_answer"


class CaseStepClaim(models.Model):  # U5: 모델 호출 단위를 한 번만 맡기 (원장 연결에서 쓴다)
    pk = models.CompositePrimaryKey("case", "gen", "step", "unit")
    case = models.ForeignKey(RelationCase, on_delete=models.DO_NOTHING, related_name="+")
    gen = models.IntegerField()
    step = models.CharField(max_length=12)
    unit = models.CharField(max_length=20)
    claimed_at = models.DateTimeField(auto_now_add=True)
    claim_token = models.UUIDField(null=True, blank=True)  # U9: 현재 실행의 소유 표식 (NULL = 소유자 없음)
    execution_count = models.SmallIntegerField(default=0)  # U9: 논리적 실행 횟수 (claim 을 끝내도 유지)
    last_reason = models.CharField(max_length=40, null=True, blank=True)  # U9: 마지막 획득 이유 (진단용)
    recovery_count = models.SmallIntegerField(default=0)  # U9: 자동 복구가 job 을 등록한 횟수 (job 이력이 지워져도 한도가 유지된다)

    class Meta:
        managed = False
        db_table = "case_step_claim"


class CaseInvite(models.Model):  # U10: 초대 코드의 다이제스트만 둔다 (코드 원문 없음)
    id = models.BigAutoField(primary_key=True)
    case = models.ForeignKey(RelationCase, on_delete=models.DO_NOTHING, related_name="+")
    token_digest = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField()
    consumed_at = models.DateTimeField(null=True)
    revoked_at = models.DateTimeField(null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        managed = False
        db_table = "case_invite"


class CaseInviteAttempt(models.Model):  # U10: 초대 발급·입력 시도 기록 (시도 제한용)
    id = models.BigAutoField(primary_key=True)
    user = models.ForeignKey(AppUser, on_delete=models.DO_NOTHING, related_name="+")
    kind = models.CharField(max_length=10)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        managed = False
        db_table = "case_invite_attempt"


class CaseSideSafety(models.Model):  # U11: 참여자별 모델 안전 검사 결과 (내부 기록. 종류·원문 없음)
    pk = models.CompositePrimaryKey("case", "side")
    case = models.ForeignKey(RelationCase, on_delete=models.DO_NOTHING, related_name="+")
    side = models.CharField(max_length=1)
    gen = models.IntegerField()
    input_ver = models.IntegerField()
    result = models.CharField(max_length=10)  # SAFE | RISK | UNCERTAIN | ERROR
    self_harm = models.BooleanField(default=False)  # U13: 이 참여자의 위험이 자해(SELF_HARM)였는가. B 쪽 기록용 (다른 종류·원문은 두지 않는다)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        managed = False
        db_table = "case_side_safety"


class CaseComparison(models.Model):  # U11: 비교 결과 최소 산출물 (비교가 끝나면 트리거가 지운다)
    case = models.OneToOneField(RelationCase, primary_key=True, on_delete=models.DO_NOTHING, related_name="+")
    gen = models.IntegerField()
    input_ver = models.IntegerField()
    result = models.CharField(max_length=5)  # DONE | HELD
    body = models.JSONField()
    prompt_version = models.CharField(max_length=20, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        managed = False
        db_table = "case_comparison"


class CasePlusMembership(models.Model):  # U16: 발표용 회원권 (실제 청구 없음, 결제 정보 칸 없음)
    id = models.BigAutoField(primary_key=True)
    user = models.ForeignKey(AppUser, on_delete=models.DO_NOTHING, related_name="+")
    status = models.CharField(max_length=10, default="ACTIVE")  # ACTIVE | CANCELED | EXPIRED
    method = models.CharField(max_length=5)  # CARD | EASY | PHONE
    price = models.IntegerField()
    provider = models.CharField(max_length=10, default="DEMO")
    approval_no = models.CharField(max_length=20, unique=True)
    paid_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    canceled_at = models.DateTimeField(null=True)

    class Meta:
        managed = False
        db_table = "case_plus_membership"
