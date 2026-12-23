"""사연 접수·조회·삭제 서비스 (F3-01, F3-02, F3-06 1차).

접수 한 번 = 트랜잭션 하나:
  제재 확인 → relation_case INSERT(DB 가 동의·하루 한도 강제) → SafetyGate(원문 기준 위험 검사 + 개인정보 마스킹)
  → case_statement(side A) 에 '마스킹된 글만' 저장 → 위험이면 case_safety_flag(RULE) INSERT (트리거가 SAFETY_REDIRECT 로 전환)
  → 위험이 없으면 CASE_LLM job(step=INTAKE) 큐잉.

원문 보관: 원문(마스킹 전)은 어디에도 저장하지 않는다. DB·job payload·로그 모두 마스킹본 또는 id 만 쓴다.
(외부 LLM 으로는 이 마스킹본만 나간다. 단, 마스킹은 규칙 기반이라 완전하지 않다 — safety_gate 모듈 주석 참고.)
"""

from __future__ import annotations

from django.db import connection, transaction

from cases import consent_notice, jobq, plus, safety_gate
from cases.models import CaseStatement, RelationCase
from cases.safety_info import BLOCK_CODES, DISCLAIMER, block_message, safety_payload
from common.errors import ApiError, db_errors

STATEMENT_LIMITS = {"event": 3000, "own_view": 2000, "partner_view": 2000, "background": 2000, "question": 500}
TITLE_MAX, NOTE_MAX = 100, 100


def _not_found() -> ApiError:
    return ApiError("CONTENT_NOT_FOUND", "사연을 찾을 수 없어요", status=404)


def _config_int(key: str, default: int) -> int:
    with connection.cursor() as cur:
        cur.execute("SELECT case_config_int(%s, %s)", [key, default])
        return cur.fetchone()[0]


def _dual_budget() -> int:
    from cases.llm.send_boundary import dual_token_budget

    return dual_token_budget()


def _can_use(user_id) -> bool:
    with connection.cursor() as cur:
        cur.execute("SELECT user_can_use(%s, 'CASE')", [user_id])
        return cur.fetchone()[0]


def _statement_dict(case_id: int) -> dict | None:  # 사연 작성자(A) 본인의 진술. B 진술은 어떤 SOLO 응답에도 나가지 않는다
    st = CaseStatement.objects.filter(case_id=case_id, side="A").first()
    if st is None:
        return None
    return {k: getattr(st, k) for k in STATEMENT_LIMITS}


def case_summary(c: RelationCase) -> dict:
    if c.status == "SAFETY_REDIRECT":  # 안전 전환 사연은 제목도 내보내지 않는다
        return {"id": c.id, "status": c.status, "title": None, "created_at": c.created_at}
    return {"id": c.id, "status": c.status, "title": c.title, "created_at": c.created_at}


def case_detail(c: RelationCase) -> dict:
    if c.status == "SAFETY_REDIRECT":  # 진술·관계 메모를 읽기 전에 분기한다
        return {
            "id": c.id, "status": c.status, "title": None, "created_at": c.created_at,
            "safety": safety_payload(case_id=c.id), "disclaimer": DISCLAIMER,
        }
    if c.mode == "DUAL":  # 양측 진술 사연: 작성자 본인의 진술과 접수 상태만. 비교 진행·상대 정보는 /cases/{id}/dual 이 맡는다
        return {**case_summary(c), "mode": c.mode, "headcount": c.headcount, "relationship_period": c.relationship_note, "question_count": 0, "updated_at": c.updated_at,
                "statement": _statement_dict(c.id), "disclaimer": DISCLAIMER, "safety": None}
    from cases import pipeline

    safety = pipeline.safety_state(c.id)  # 본문을 읽기 전에 최신 상태를 한 번 읽고 이 값으로만 가른다
    if safety["status"] == "SAFETY_REDIRECT":  # 이 요청 도중 안전 전환됐다
        return {"id": c.id, "status": safety["status"], "title": None, "created_at": c.created_at,
                "safety": safety_payload(case_id=c.id), "disclaimer": DISCLAIMER}
    if safety["blocked"]:
        # 안전 확인을 못 마침(끝난 사연의 재검사 포함): 위험 종류는 만들지 않고 안내만. 진술·관계 메모는 읽지도 않는다
        fl = safety["blocked"]
        return {**case_summary(c), "status": safety["status"], "failure": {**fl, "message": block_message(fl["code"])},
                "safety": safety_payload(uncertain=True), "disclaimer": DISCLAIMER}
    if safety["rechecking"]:  # 재검사 중에도 본문은 내보내지 않는다
        return {**case_summary(c), "status": safety["status"], "safety_check": "RUNNING", "disclaimer": DISCLAIMER}
    d = case_summary(c)
    d.update(
        mode=c.mode,
        headcount=c.headcount,
        relationship_period=c.relationship_note,
        question_count=c.question_count,
        updated_at=c.updated_at,
        statement=_statement_dict(c.id),
        disclaimer=DISCLAIMER,
        safety=None,
    )
    if c.status == "FAILED":  # 실패 이유 코드·단계 (T3-06: job 테이블에 남긴 기록. 없으면 None)
        d["failure"] = pipeline.failure_info(c.id)
    return d


def submit_case(user_id, data: dict) -> dict:
    """사연 접수. data: title, event, own_view, partner_view, background, question, relationship_period, headcount(2~10, 3 이상은 플러스 회원)."""
    mode = data.get("mode", "SOLO")
    if mode not in ("SOLO", "DUAL"):
        raise ApiError("CASE_MODE_UNSUPPORTED", "지원하지 않는 사연 종류예요", status=422)
    headcount = data.get("headcount", plus.FREE_PEOPLE)
    if not plus.FREE_PEOPLE <= headcount <= plus.MAX_PEOPLE:
        raise ApiError("VALIDATION_ERROR", "인원 수가 올바르지 않아요", status=422, field="headcount")
    if mode == "DUAL" and headcount > plus.FREE_PEOPLE:
        raise ApiError("VALIDATION_ERROR", "3명 이상 사연은 혼자 쓰기로만 접수할 수 있어요", status=422, field="headcount")
    if mode == "DUAL":
        from cases import dual

        dual.require_enabled()  # 공개 스위치(CASES_DUAL_ENABLED)가 꺼져 있으면 새 DUAL 사연을 받지 않는다
    if not _can_use(user_id):
        raise ApiError("SANCTIONED", "사연 기능을 쓸 수 없는 상태예요", status=403, scope="CASE")

    if not consent_notice.has_current_consent(user_id, "CASE_AI_PROCESSING"):  # DB 는 종류만 보므로 버전은 여기서
        raise ApiError("CONSENT_REQUIRED", "AI 분석 동의가 필요해요", status=403, kind="CASE_AI_PROCESSING")
    if headcount > plus.FREE_PEOPLE:  # INSERT 전에 거절해 하루 접수 한도를 쓰지 않는다
        plus.require_member(user_id)

    data = dict(data)
    data["title"] = (data.get("title") or "").strip()
    data["event"] = (data.get("event") or "").strip()
    if not data["title"] or not data["event"]:  # 공백뿐인 제목·본문은 DB 에 닿기 전에 막는다
        raise ApiError("VALIDATION_ERROR", "제목과 사연 내용을 입력해 주세요", status=422)
    for k in ("own_view", "partner_view", "background", "question", "relationship_period"):
        if data.get(k) is not None:
            data[k] = data[k].strip() or None

    fields = {"title": data["title"], "relationship_period": data.get("relationship_period")}
    fields.update({k: data.get(k) for k in STATEMENT_LIMITS})
    gate = safety_gate.check_fields(fields)
    m = gate.masked
    limits = {"title": TITLE_MAX, "relationship_period": NOTE_MAX, **STATEMENT_LIMITS}
    for name, limit in limits.items():  # 마스킹 자리표시자가 원문보다 길어 한도를 넘는 드문 경우
        if m[name] is not None and len(m[name]) > limit:
            raise ApiError("VALIDATION_ERROR", f"{name} 길이가 너무 길어요", status=422)

    with db_errors(), transaction.atomic():
        case = RelationCase.objects.create(
            author_id=user_id,
            mode=mode,
            headcount=headcount,
            title=m["title"],
            relationship_note=m["relationship_period"],
            token_budget=_dual_budget() if mode == "DUAL" else _config_int("CASE_TOKEN_BUDGET", 100000),  # DUAL: 안전 검사 둘 + 비교(재시도 포함)를 한 예산에 (send_boundary.dual_token_budget)
            input_ver=1,  # U6: 접수한 글 = 첫 입력. 모델 안전 검사(SAFETY)가 확인하기 전에는 다음 단계로 못 간다
        )
        CaseStatement.objects.create(case=case, side="A", **{k: m[k] for k in STATEMENT_LIMITS})
        if mode == "DUAL":
            from cases import dual

            dual.register_author(case.id, user_id)  # A 를 참여자로. DUAL 은 초대·상대 제출·연결 확인 전에는 아무 job 도 만들지 않는다
        if gate.risky:
            with connection.cursor() as cur:
                for kind in gate.risk_kinds:
                    cur.execute(
                        "INSERT INTO case_safety_flag (case_id, kind, detected_by) VALUES (%s, %s, 'RULE')",
                        [case.id, kind],
                    )
        elif mode == "SOLO":
            jobq.enqueue("CASE_LLM", {"case_id": case.id, "step": "SAFETY", "gen": 0, "ver": 1})  # 통과하면 INTAKE 가 이어진다
        case = RelationCase.objects.get(id=case.id)  # 트리거가 바꾼 상태를 읽는다
    out = case_detail(case)
    out["pii_masked"] = gate.pii_types
    return out


def _list_safety_check(c: RelationCase) -> str | None:
    """목록용 안전 표시. pipeline.safety_state 와 같은 규칙을 이미 읽은 행에서 계산한다.
    UNCERTAIN: 안전 확인을 못 마쳐 멈춘 기록이 있고 아직 확인 전 / RUNNING: 끝난 사연의 재검사 진행 중 / 그 밖에는 None."""
    if c.input_ver <= 0 and c.status in ("COMPLETED", "DEFERRED") and c.mode != "DUAL":
        return "UNCERTAIN"  # input_ver=0 인 옛·비정상 완료 사연 (#46): safety_state 와 같다
    if c.input_ver <= 0 or c.safety_ver >= c.input_ver or c.status not in ("FAILED", "COMPLETED", "DEFERRED"):
        return None
    if c.fail_code in BLOCK_CODES:
        return "UNCERTAIN"
    return "RUNNING" if c.status != "FAILED" else None


def list_cases(user_id) -> list[dict]:
    qs = RelationCase.objects.filter(author_id=user_id).order_by("-created_at", "-id")
    return [{**case_summary(c), "mode": c.mode, "safety_check": _list_safety_check(c)} for c in qs]  # 이미 읽은 행으로 가른다 (사연마다 따로 묻지 않는다)


def get_case(user_id, case_id: int) -> dict:
    c = RelationCase.objects.filter(id=case_id, author_id=user_id).first()
    if c is None:  # 없는 사연과 남의 사연을 구별하지 않는다
        raise _not_found()
    return case_detail(c)


def delete_case(user_id, case_id: int) -> None:
    with db_errors(), transaction.atomic(), connection.cursor() as cur:
        # 안전 알림 job 의 당사자 스냅샷(payload.parties)은 job 을 등록하는 트리거·서비스가 이미 넣어 둔다 (U13). 여기서 따로 채우지 않는다: 작업자가 먼저 가져간 job 은 갱신이 보이지 않고, 작성자 탈퇴 CASCADE 는 이 함수를 거치지 않는다
        cur.execute("DELETE FROM relation_case WHERE id = %s AND author_id = %s", [case_id, user_id])
        if cur.rowcount == 0:
            raise _not_found()


# ---------------------------------------------------------------- 동의 (CASE_AI_PROCESSING · CASE_PUBLIC)
CONSENT_KINDS = consent_notice.KINDS


def _check_kind(kind: str) -> None:
    if kind not in CONSENT_KINDS:
        raise ApiError("VALIDATION_ERROR", "동의 종류가 올바르지 않아요", status=422, field="kind")


def get_consents(user_id) -> list[dict]:
    """종류별 현재 고지문·버전과 내 동의 상태. agreed 는 '현재 버전의 살아 있는 동의'가 있을 때만 true."""
    with connection.cursor() as cur:
        cur.execute("SELECT kind, version, agreed_at FROM consent WHERE user_id = %s AND kind = ANY(%s) AND withdrawn_at IS NULL",
                    [str(user_id), list(CONSENT_KINDS)])
        have = {r[0]: (r[1], r[2]) for r in cur.fetchall()}
    out = []
    for k in CONSENT_KINDS:
        cur_v = consent_notice.current_version(k)
        v = have.get(k)
        agreed = v is not None and v[0] == cur_v
        out.append({"kind": k, "current_version": cur_v, "notice": consent_notice.NOTICE[k], "agreed": agreed,
                    "agreed_version": v[0] if v else None, "agreed_at": v[1] if agreed else None})
    return out


def grant_consent(user_id, kind: str, version: str) -> dict:
    """동의 기록. version 은 서버가 정한 현재 버전이어야 한다. 현재 버전 동의가 이미 있으면 그대로(멱등).
    옛 버전 동의가 살아 있으면 철회로 닫아 이력을 남기고 새 행을 넣는다."""
    _check_kind(kind)
    version = (version or "").strip()  # 검증과 이후 모든 SQL 이 같은 정규화 값을 쓴다
    if version != consent_notice.current_version(kind):
        raise ApiError("CONSENT_VERSION_INVALID", "현재 고지문 버전에 동의해 주세요", status=422,
                       current_version=consent_notice.current_version(kind))
    with transaction.atomic(), connection.cursor() as cur:
        # 공용 동의 변경(accounts ConsentService)과 같은 순서: 계정 행 FOR UPDATE → 동의 행 → (사연 행)
        cur.execute("SELECT 1 FROM app_user WHERE id = %s FOR UPDATE", [str(user_id)])
        cur.execute("SELECT 1 FROM consent WHERE user_id = %s AND kind = %s AND withdrawn_at IS NULL AND version = %s",
                    [str(user_id), kind, version])
        if cur.fetchone() is None:  # 현재 버전의 살아 있는 동의가 없었다: 새 행을 넣는다
            cur.execute("UPDATE consent SET withdrawn_at = now() WHERE user_id = %s AND kind = %s AND withdrawn_at IS NULL AND version <> %s",
                        [str(user_id), kind, version])
            cur.execute("INSERT INTO consent (user_id, kind, version) VALUES (%s, %s, %s) "
                        "ON CONFLICT (user_id, kind) WHERE withdrawn_at IS NULL DO NOTHING", [str(user_id), kind, version])
            if kind == "CASE_AI_PROCESSING":  # 이미 진술을 낸 참여자의 기존 비교는 끝낸다 (공용 POST 로 동의 행이 교체됐다가 돌아온 경우에도 이전 결과가 되살아나지 않는다)
                from cases import dual

                dual.on_consent_renewed(user_id)
    return next(c for c in get_consents(user_id) if c["kind"] == kind)


def withdraw_consent(user_id, kind: str) -> None:
    """동의 철회(withdrawn_at 기록). 살아 있는 동의가 없어도 오류 없이 끝난다(멱등)."""
    _check_kind(kind)
    with transaction.atomic(), connection.cursor() as cur:
        cur.execute("SELECT 1 FROM app_user WHERE id = %s FOR UPDATE", [str(user_id)])  # 공용 철회와 같은 순서: 계정 행 먼저
        # now() 는 트랜잭션을 시작한 시각이다: 위 잠금을 기다리는 사이 낸 공개 신청보다 앞선 시각이 되지 않게 잠근 뒤의 시각을 쓴다
        cur.execute("UPDATE consent SET withdrawn_at = clock_timestamp() WHERE user_id = %s AND kind = %s AND withdrawn_at IS NULL",
                    [str(user_id), kind])
        if kind == "CASE_AI_PROCESSING":  # 진행 중인 양측 진술 비교에서 빠진다 (철회자의 진술·산출물은 종료 트리거가 지운다)
            from cases import dual

            dual.on_consent_withdrawn(user_id)
