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

from cases import safety_gate
from cases.handlers import ensure_registered
from cases.models import CaseStatement, RelationCase
from cases.safety_info import DISCLAIMER, safety_payload
from common import jobs
from common.errors import ApiError, db_errors

STATEMENT_LIMITS = {"event": 3000, "own_view": 2000, "partner_view": 2000, "background": 2000, "question": 500}
TITLE_MAX, NOTE_MAX = 100, 100


def _not_found() -> ApiError:
    return ApiError("CONTENT_NOT_FOUND", "사연을 찾을 수 없어요", status=404)


def _config_int(key: str, default: int) -> int:
    with connection.cursor() as cur:
        cur.execute("SELECT case_config_int(%s, %s)", [key, default])
        return cur.fetchone()[0]


def _can_use(user_id) -> bool:
    with connection.cursor() as cur:
        cur.execute("SELECT user_can_use(%s, 'CASE')", [user_id])
        return cur.fetchone()[0]


def _statement_dict(case_id: int) -> dict | None:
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
            "safety": safety_payload(), "disclaimer": DISCLAIMER,
        }
    d = case_summary(c)
    d.update(
        mode=c.mode,
        relationship_period=c.relationship_note,
        question_count=c.question_count,
        updated_at=c.updated_at,
        statement=_statement_dict(c.id),
        disclaimer=DISCLAIMER,
        safety=None,
    )
    if c.status == "FAILED":  # 실패 이유 코드·단계 (T3-06: job 테이블에 남긴 기록. 없으면 None)
        from cases import pipeline

        d["failure"] = pipeline.failure_info(c.id)
    return d


def submit_case(user_id, data: dict) -> dict:
    """사연 접수. data: title, event, own_view, partner_view, background, question, relationship_period."""
    if data.get("mode", "SOLO") != "SOLO":
        raise ApiError("CASE_MODE_UNSUPPORTED", "지금은 혼자 쓰는 사연만 받아요", status=422)
    if not _can_use(user_id):
        raise ApiError("SANCTIONED", "사연 기능을 쓸 수 없는 상태예요", status=403, scope="CASE")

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
            mode="SOLO",
            title=m["title"],
            relationship_note=m["relationship_period"],
            token_budget=_config_int("CASE_TOKEN_BUDGET", 12000),
            input_ver=1,  # U6: 접수한 글 = 첫 입력. 모델 안전 검사(SAFETY)가 확인하기 전에는 다음 단계로 못 간다
        )
        CaseStatement.objects.create(case=case, side="A", **{k: m[k] for k in STATEMENT_LIMITS})
        if gate.risky:
            with connection.cursor() as cur:
                for kind in gate.risk_kinds:
                    cur.execute(
                        "INSERT INTO case_safety_flag (case_id, kind, detected_by) VALUES (%s, %s, 'RULE')",
                        [case.id, kind],
                    )
        else:
            ensure_registered()
            jobs.enqueue("CASE_LLM", {"case_id": case.id, "step": "SAFETY", "gen": 0, "ver": 1})  # 통과하면 INTAKE 가 이어진다
        case = RelationCase.objects.get(id=case.id)  # 트리거가 바꾼 상태를 읽는다
    out = case_detail(case)
    out["pii_masked"] = gate.pii_types
    return out


def list_cases(user_id) -> list[dict]:
    qs = RelationCase.objects.filter(author_id=user_id).order_by("-created_at", "-id")
    return [case_summary(c) for c in qs]


def get_case(user_id, case_id: int) -> dict:
    c = RelationCase.objects.filter(id=case_id, author_id=user_id).first()
    if c is None:  # 없는 사연과 남의 사연을 구별하지 않는다
        raise _not_found()
    return case_detail(c)


def delete_case(user_id, case_id: int) -> None:
    with db_errors(), connection.cursor() as cur:
        cur.execute("DELETE FROM relation_case WHERE id = %s AND author_id = %s", [case_id, user_id])
        if cur.rowcount == 0:
            raise _not_found()
