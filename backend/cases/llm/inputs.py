"""목적별 입력 빌더 + 입력 스키마 (T3-05 / Astra 1번).

외부로 나가는 payload 는 호출자가 아니라 전송 경계가 DB 에서 직접 만든다.
  - 그 사연(case_id) 의 행만 읽는다: relation_case(제목·관계 메모), case_statement(side='A'), case_turn(side='A'),
    case_extraction, case_analysis, case_verdict, persona(코드·표시 이름·rubric.focus 만. reference_note 는 절대 안 읽는다).
  - 사연 모드가 SOLO 가 아니면 막는다 (DUAL 의 B 진술이 A 의 동의로 나가는 길을 아예 두지 않는다).
  - payload 의 키·형태는 아래 pydantic 입력 스키마(extra="forbid")가 정한다. 스키마에 없는 키·값은 나갈 수 없다.
  - 호출자가 줄 수 있는 `extra` 는 목적별 EXTRA 모델이 받는 비(非)자유문장 제어값뿐이다 (코드 패턴·열거형·작은 정수).
DB 에서 읽은 모델 출력(extraction/analysis/verdict)도 해당 출력 스키마로 다시 검증한다 (깨졌으면 INPUT_INVALID).
"""

from __future__ import annotations

from typing import Annotated, Literal

import json

from django.db import connection
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from cases import safety_gate, verdict_rules
from cases.llm import gateway as g
from cases.llm import residual
from cases.llm import schemas as s


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ---- extra (자유 문장 금지) ----
class NoExtra(_Strict):
    pass


class AnalyzeExtra(_Strict):
    persona_code: Annotated[str, Field(pattern=r"^[A-Z_]{1,20}$")]


class VerdictExtra(_Strict):
    """판정 교정 호출: 이전 응답이 기준을 못 채운 사유 코드만 (실패한 응답 원문·사연 글은 넣지 않는다)."""

    reasons: list[Literal["BAD_QUOTE", "FEW_GROUNDS", "FEW_AREAS", "AREA_LINK", "AREAS_INCOMPLETE", "PARTY_GROUNDS", "BEHAVIOR_GROUNDS"]] = Field(default_factory=list, max_length=7)


class SafetyExtra(_Strict):
    side: Literal["A", "B"] | None = None  # 양측 진술(DUAL)의 참여자별 안전 검사: 그 참여자의 진술만으로 입력을 만든다 (SOLO 는 비운다)


EXTRA: dict[str, type[_Strict]] = {
    g.INTAKE_EXTRACT: NoExtra, g.QUESTION: NoExtra, g.SAFETY_CHECK: SafetyExtra,
    g.ANALYZE: AnalyzeExtra, g.VERDICT: VerdictExtra, g.COACHING: NoExtra, g.PUBLIC_SUMMARY: NoExtra, g.COMPARE: NoExtra,
}


# ---- payload (입력) 스키마 ----
class StatementIn(_Strict):
    title: str = Field(max_length=100)
    relationship: str | None = Field(default=None, max_length=100)
    event: str = Field(max_length=3000)
    own_view: str | None = Field(default=None, max_length=2000)
    partner_view: str | None = Field(default=None, max_length=2000)
    background: str | None = Field(default=None, max_length=2000)
    question: str | None = Field(default=None, max_length=500)


class TurnIn(_Strict):
    seq: int = Field(ge=1, le=7)
    topic: s.Topic
    question: str = Field(max_length=500)
    answer: str | None = Field(default=None, max_length=2000)
    answer_unknown: bool


class PersonaIn(_Strict):
    code: str = Field(max_length=20)
    display_name: str = Field(max_length=30)
    focus: list[str] = Field(max_length=8)


class AnalysisIn(_Strict):
    persona_code: str = Field(max_length=20)
    body: s.AnalysisOut


class VerdictIn(_Strict):
    result: Literal["SCORED", "DEFERRED"]
    responsibility_a: int | None = Field(default=None, ge=0, le=100)
    responsibility_b: int | None = Field(default=None, ge=0, le=100)
    trash_a: int | None = Field(default=None, ge=0, le=100)
    trash_b: int | None = Field(default=None, ge=0, le=100)
    grounds: list[s.Ground] = Field(max_length=8)
    limits: str = Field(max_length=300)


class IntakeIn(_Strict):
    statement: StatementIn


class SafetyIn(_Strict):
    statement: StatementIn
    turns: list[TurnIn] = Field(max_length=7)
    # 규칙 2단계(B): 문맥에 따라 뜻이 갈리는 표현이 걸린 위험 종류. 모델이 이 종류를 특히 확인한다 (열거형만, 자유 문장 아님)
    rule_hints: list[s.RiskKind] = Field(default_factory=list, max_length=7)


class SideStatementIn(_Strict):
    """DUAL 참여자 한 사람의 마스킹된 진술. 제목·관계 메모는 작성자(A)만 가진다 (B 는 None)."""

    title: str | None = Field(default=None, max_length=100)
    relationship: str | None = Field(default=None, max_length=100)
    event: str = Field(max_length=3000)
    own_view: str | None = Field(default=None, max_length=2000)
    partner_view: str | None = Field(default=None, max_length=2000)
    background: str | None = Field(default=None, max_length=2000)
    question: str | None = Field(default=None, max_length=500)


class DualSafetyIn(_Strict):
    """DUAL 참여자별 안전 검사 입력: 그 참여자의 진술 하나와 규칙 B 힌트뿐이다 (상대 진술·추가 질문 없음)."""

    statement: SideStatementIn
    rule_hints: list[s.RiskKind] = Field(default_factory=list, max_length=7)


class CompareSide(_Strict):
    """비교 입력의 한쪽 진술: 근거로 쓸 수 있는 네 칸만 (제목·관계 메모·AI 에게 한 질문은 보내지 않는다)."""

    event: str = Field(max_length=3000)
    own_view: str | None = Field(default=None, max_length=2000)
    partner_view: str | None = Field(default=None, max_length=2000)
    background: str | None = Field(default=None, max_length=2000)


class CompareIn(_Strict):
    a: CompareSide
    b: CompareSide


class PublicSummaryIn(_Strict):
    """공개 요약 입력: 진술과 추가 질문 답만. 판정·분석·개인 지수는 보내지 않는다 (요약에 AI 결과가 섞이지 않게)."""

    statement: StatementIn
    turns: list[TurnIn] = Field(max_length=7)


class QuestionIn(_Strict):
    """QUESTION 입력 (S2 슬림): 추출 전체(events·views·facts·guesses) 대신, 서버가 계산한 '아직 해결되지 않은 필수 주제'(중요한 순)만 보낸다."""

    statement: StatementIn
    required_topics: list[s.Topic] = Field(max_length=7)
    final_check: bool = False  # 필수 주제는 모두 끝났다. 마지막 답에서 새로 드러난 핵심 사실이 있는지 한 번만 확인한다
    turns: list[TurnIn] = Field(max_length=7)
    asked_topics: list[s.Topic] = Field(max_length=7)
    remaining_questions: int = Field(ge=0, le=7)


class AnalyzeIn(_Strict):
    statement: StatementIn
    extraction: s.IntakeExtraction
    turns: list[TurnIn] = Field(max_length=7)
    persona: PersonaIn


class VerdictInput(_Strict):
    statement: StatementIn
    extraction: s.IntakeExtraction
    turns: list[TurnIn] = Field(max_length=7)
    analyses: list[AnalysisIn] = Field(max_length=4)
    correction_reasons: list[str] = Field(default_factory=list, max_length=7)  # 교정 호출일 때만 (사유 코드)


class CoachingIn(_Strict):
    extraction: s.IntakeExtraction
    turns: list[TurnIn] = Field(max_length=7)
    verdict: VerdictIn | None = None


INPUT_MODELS: dict[str, type[_Strict]] = {
    g.INTAKE_EXTRACT: IntakeIn, g.SAFETY_CHECK: SafetyIn, g.QUESTION: QuestionIn,
    g.ANALYZE: AnalyzeIn, g.VERDICT: VerdictInput, g.COACHING: CoachingIn, g.PUBLIC_SUMMARY: PublicSummaryIn, g.COMPARE: CompareIn,
}


def _blocked(code: str) -> g.LLMBlocked:
    return g.LLMBlocked(code)


def validate_extra(purpose: str, extra: dict | None) -> BaseModel:
    try:
        return EXTRA[purpose].model_validate(extra or {})
    except ValidationError:
        raise _blocked("EXTRA_INVALID") from None  # 메시지에 입력값이 담기므로 버린다


def _j(v):
    """JSONB 는 드라이버 설정에 따라 str 로 올 수 있다."""
    return json.loads(v) if isinstance(v, (str, bytes)) else v


def _q(sql: str, params: list) -> list[tuple]:
    with connection.cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchall()


def _statement(case_id: int) -> dict:
    rows = _q(
        """SELECT c.title, c.relationship_note, c.mode, s.event, s.own_view, s.partner_view, s.background, s.question
             FROM relation_case c LEFT JOIN case_statement s ON s.case_id = c.id AND s.side = 'A'
            WHERE c.id = %s""",
        [case_id],
    )
    if not rows:
        raise _blocked("CONTENT_NOT_FOUND")
    title, note, mode, event, own, partner, bg, question = rows[0]
    if mode != "SOLO":
        raise _blocked("CASE_MODE_UNSUPPORTED")
    if event is None:
        raise _blocked("INPUT_MISSING")
    return {"title": title, "relationship": note, "event": event, "own_view": own, "partner_view": partner,
            "background": bg, "question": question}


def _dual_statements(case_id: int) -> tuple[str, dict[str, dict]]:
    """DUAL 사연의 (제목, side → 마스킹된 진술 칸들). SOLO 이면 막는다 (SOLO 입력은 SOLO 빌더만)."""
    rows = _q("SELECT mode, title, relationship_note FROM relation_case WHERE id = %s", [case_id])  # 제목·관계 메모는 A 의 글이다
    if not rows:
        raise _blocked("CONTENT_NOT_FOUND")
    if rows[0][0] != "DUAL":
        raise _blocked("CASE_MODE_UNSUPPORTED")
    out: dict[str, dict] = {}
    for side, event, own, partner, bg, question in _q(
            "SELECT side, event, own_view, partner_view, background, question FROM case_statement WHERE case_id = %s", [case_id]):
        out[side] = {"event": event, "own_view": own, "partner_view": partner, "background": bg, "question": question}
    return rows[0][1], {k: v | ({"title": rows[0][1], "relationship": rows[0][2]} if k == "A" else {}) for k, v in out.items()}


def dual_statements(case_id: int) -> tuple[dict, dict]:
    """(A 진술 칸들, B 진술 칸들): 비교 근거 검증용. 저장된 마스킹 진술이다."""
    _, st = _dual_statements(case_id)
    return st.get("A", {}), st.get("B", {})


def _dual_side(case_id: int, side: str) -> dict:
    _, st = _dual_statements(case_id)
    if side not in st:
        raise _blocked("INPUT_MISSING")
    return st[side]


def dual_rule_hints(case_id: int, side: str) -> list[str]:
    """DUAL 참여자 한 사람의 저장된(마스킹된) 진술 칸마다 검사한 규칙 B 힌트 (그 사람의 글만 본다. 칸을 이어 붙이지 않는다)."""
    hints: set[str] = set()
    for v in _dual_side(case_id, side).values():
        if isinstance(v, str):
            hints.update(safety_gate.detect_hints(v))
    return [k for k in safety_gate.RISK_KINDS if k in hints]


def _turns(case_id: int) -> list[dict]:
    rows = _q(
        "SELECT seq, topic, question, answer, answer_unknown FROM case_turn WHERE case_id = %s AND side = 'A' ORDER BY seq",
        [case_id],
    )
    return [{"seq": r[0], "topic": r[1], "question": r[2], "answer": r[3], "answer_unknown": r[4]} for r in rows]


def _extraction(case_id: int) -> dict:
    rows = _q("SELECT body FROM case_extraction WHERE case_id = %s", [case_id])
    if not rows:
        raise _blocked("INPUT_MISSING")
    return _j(rows[0][0])


def _persona(code: str) -> dict:
    rows = _q("SELECT code, display_name, rubric FROM persona WHERE code = %s", [code])  # reference_note 는 읽지 않는다
    if not rows:
        raise _blocked("EXTRA_INVALID")
    c, name, rubric = rows[0]
    focus = (_j(rubric) or {}).get("focus", [])
    return {"code": c, "display_name": name, "focus": [x for x in focus if isinstance(x, str)]}


def _analyses(case_id: int) -> list[dict]:
    rows = _q("SELECT persona_code, body FROM case_analysis WHERE case_id = %s ORDER BY persona_code", [case_id])
    return [{"persona_code": r[0], "body": _j(r[1])} for r in rows]


def _verdict(case_id: int) -> dict | None:
    rows = _q(
        "SELECT result, responsibility_a, responsibility_b, trash_a, trash_b, grounds, limits FROM case_verdict WHERE case_id = %s",
        [case_id],
    )
    if not rows:
        return None
    r = rows[0]
    return {"result": r[0], "responsibility_a": r[1], "responsibility_b": r[2], "trash_a": r[3], "trash_b": r[4],
            "grounds": _j(r[5]), "limits": r[6]}


def safety_rule_hints(case_id: int) -> list[str]:
    """저장된(마스킹된) 진술·답에 규칙 B 단계(문맥 의존)가 걸린 위험 종류. A 단계가 걸린 글은 접수 때 이미 안전 전환되었다.
    칸마다 따로 검사한다 (칸을 이어 붙여 생기는 가짜 매치를 막는다)."""
    st = _statement(case_id)
    texts = [v for v in st.values() if isinstance(v, str)]
    texts += [t["answer"] for t in _turns(case_id) if t["answer"]]
    hints: set[str] = set()
    for text in texts:
        hints.update(safety_gate.detect_hints(text))
    return [k for k in safety_gate.RISK_KINDS if k in hints]


def name_sources(purpose: str, case_id: int, extra: dict | None = None) -> list[str]:
    """가명으로 바꿀 이름을 **찾기만** 하는 글 (보내지 않는다). 앞 단계가 되돌린 실명이 특이한 꼴로 다음 입력에 들어가도 가려지게
    저장된 원문에서도 이름을 찾는다. SOLO: 진술 칸 전부 + 질문·답변 + 추출·분석 본문(아직 없으면 건너뜀).
    DUAL(COMPARE, side 가 있는 안전 검사): 없음 — payload 에 있는 글만 본다 (한쪽 안전 검사에서 상대 글을 읽지 않는다)."""
    if purpose == g.COMPARE or (extra or {}).get("side"):
        return []
    extraction = [_j(r[0]) for r in _q("SELECT body FROM case_extraction WHERE case_id = %s", [case_id])]
    return list(residual.strings_of([_statement(case_id), _turns(case_id), extraction, _analyses(case_id)]))


def user_texts(purpose: str, case_id: int, extra: dict | None = None) -> list[str] | None:
    """SOLO 비공개 호출에서 사용자가 직접 쓴 글(진술 칸 전부 + 답변). AI 가 쓴 질문·추출·분석·판정은 넣지 않는다.
    DUAL(COMPARE, side 가 있는 안전 검사)·공개 요약은 None: 이름꼴 예외를 쓰지 않는다."""
    if purpose in (g.COMPARE, g.PUBLIC_SUMMARY) or (extra or {}).get("side"):
        return None
    texts = [*_statement(case_id).values(), *(t["answer"] for t in _turns(case_id))]
    return [t for t in texts if t]


def build_payload(purpose: str, case_id: int, extra: dict | None = None) -> dict:
    """그 사연의 행만으로 payload dict 를 만든다 (입력 스키마로 검증된 형태). 실패는 LLMBlocked(코드)."""
    ex = validate_extra(purpose, extra)
    try:
        if purpose == g.COMPARE:
            _, st = _dual_statements(case_id)
            if "A" not in st or "B" not in st:
                raise _blocked("INPUT_MISSING")
            fields = ("event", "own_view", "partner_view", "background")
            return CompareIn.model_validate({k.lower(): {f: st[k][f] for f in fields} for k in ("A", "B")}).model_dump(mode="json")
        if purpose == g.SAFETY_CHECK and getattr(ex, "side", None):
            raw = {"statement": _dual_side(case_id, ex.side), "rule_hints": dual_rule_hints(case_id, ex.side)}
            return DualSafetyIn.model_validate(raw).model_dump(mode="json")
        if purpose == g.INTAKE_EXTRACT:
            raw = {"statement": _statement(case_id)}
        elif purpose == g.SAFETY_CHECK:
            raw = {"statement": _statement(case_id), "turns": _turns(case_id), "rule_hints": safety_rule_hints(case_id)}
        elif purpose == g.PUBLIC_SUMMARY:
            raw = {"statement": _statement(case_id), "turns": _turns(case_id)}
        elif purpose == g.QUESTION:
            turns, st = _turns(case_id), _statement(case_id)
            missing = _extraction(case_id).get("missing_topics", [])
            raw = {
                "statement": st, "turns": turns,
                "required_topics": verdict_rules.unresolved_required(missing, turns, st),
                "final_check": verdict_rules.final_check_due(missing, turns, st, _max_questions()),
                "asked_topics": [t["topic"] for t in turns],
                "remaining_questions": max(0, _max_questions() - len(turns)),
            }
        elif purpose == g.ANALYZE:
            raw = {"statement": _statement(case_id), "extraction": _extraction(case_id), "turns": _turns(case_id),
                   "persona": _persona(ex.persona_code)}
        elif purpose == g.VERDICT:
            raw = {"statement": _statement(case_id), "extraction": _extraction(case_id), "turns": _turns(case_id),
                   "analyses": _analyses(case_id), "correction_reasons": list(ex.reasons)}
        else:  # COACHING
            raw = {"extraction": _extraction(case_id), "turns": _turns(case_id), "verdict": _verdict(case_id)}
        return INPUT_MODELS[purpose].model_validate(raw).model_dump(mode="json")
    except ValidationError:
        raise _blocked("INPUT_INVALID") from None


def _max_questions() -> int:
    rows = _q("SELECT case_config_int('CASE_MAX_QUESTIONS', 7)", [])
    return min(7, rows[0][0])
