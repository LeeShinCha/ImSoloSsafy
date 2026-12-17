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
from cases.llm import schemas as s


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ---- extra (자유 문장 금지) ----
class NoExtra(_Strict):
    pass


class AnalyzeExtra(_Strict):
    persona_code: Annotated[str, Field(pattern=r"^[A-Z_]{1,20}$")]


EXTRA: dict[str, type[_Strict]] = {
    g.INTAKE_EXTRACT: NoExtra, g.QUESTION: NoExtra, g.SAFETY_CHECK: NoExtra,
    g.ANALYZE: AnalyzeExtra, g.VERDICT: NoExtra, g.COACHING: NoExtra, g.PUBLIC_SUMMARY: NoExtra,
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


class CoachingIn(_Strict):
    extraction: s.IntakeExtraction
    turns: list[TurnIn] = Field(max_length=7)
    verdict: VerdictIn | None = None


INPUT_MODELS: dict[str, type[_Strict]] = {
    g.INTAKE_EXTRACT: IntakeIn, g.SAFETY_CHECK: SafetyIn, g.QUESTION: QuestionIn,
    g.ANALYZE: AnalyzeIn, g.VERDICT: VerdictInput, g.COACHING: CoachingIn, g.PUBLIC_SUMMARY: PublicSummaryIn,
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


def build_payload(purpose: str, case_id: int, extra: dict | None = None) -> dict:
    """그 사연의 행만으로 payload dict 를 만든다 (입력 스키마로 검증된 형태). 실패는 LLMBlocked(코드)."""
    ex = validate_extra(purpose, extra)
    try:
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
                   "analyses": _analyses(case_id)}
        else:  # COACHING
            raw = {"extraction": _extraction(case_id), "turns": _turns(case_id), "verdict": _verdict(case_id)}
        return INPUT_MODELS[purpose].model_validate(raw).model_dump(mode="json")
    except ValidationError:
        raise _blocked("INPUT_INVALID") from None


def _max_questions() -> int:
    rows = _q("SELECT case_config_int('CASE_MAX_QUESTIONS', 7)", [])
    return min(7, rows[0][0])
