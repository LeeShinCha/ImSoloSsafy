"""전송 경계 (send boundary): 사연 텍스트가 외부 LLM 으로 나가는 유일한 길. 서비스 코드는 call_llm() 만 부른다.

    call_llm(purpose, case_id, step=None, extra=None) -> LLMResult

payload 는 호출자가 주지 않는다. 경계가 inputs.build_payload() 로 그 사연의 행만 DB 에서 읽어 만든다 (자세한 규칙은 inputs.py).
`extra` 는 목적별 입력 모델이 받는 비(非)자유문장 제어값(예: ANALYZE 의 persona_code)뿐. `step` 은 로그용 짧은 코드.

호출 순서 (시도마다 처음부터 다시 — 스키마 재시도도 마찬가지)
  1) 입력 빌드(inputs) → mask_pii + 실명 휴리스틱으로 마스킹 → 마스킹이 멱등이 아니면 PII_REMAINING
  2) 독립 탐지기(residual.py): 마스킹 뒤에도 강한 식별 신호가 있으면 LLMBlocked("PII_REMAINING"). 이때는 예약도 llm_run 도 만들지 않는다
     (모델 호출이 없었으므로. 막힌 횟수는 WARNING 로그에 유형만 남는다).
  3) 가명(pseudonym.py): 1) 을 마친 payload 는 그대로 두고, 흔한 이름을 '〈렌〉' 꼴 가명으로 바꾼 사본을 만든다. 게이트웨이에는 이 사본만 넘긴다.
     이름은 이 payload 와 저장된 원문(inputs.name_sources), 그 원문을 1) 처럼 가린 사본에서 찾는다. 보내는 글이 바뀐 호출에만 이름 표기 안내(prompts.name_note)를 붙인다.
     가명을 씌운 글에 실명이 남거나 가명이 모자라면 PII_REMAINING (예약 전). 대응표는 시도 한 번 동안 메모리에만 있다.
  4) ledger.reserve(): 사연 존재·안전 전환 아님·동의·예산을 원자적 조건부 UPDATE 로 확인하며 추정 토큰을 예약 (실제로 보내는 프롬프트·글 기준)
  5) 게이트웨이 호출 → 가명 글을 통째 복사했는지 확인 → 가명을 되돌림 → 출력 위생(원문 통째 복사 거부·마스킹·잔존 탐지·스키마 재검증).
     공개 요약·비교는 호출자가 저장 전에 LLMResult.aliases 로 이름을 '아무개' 로 바꾼다
  6) ledger.settle(): 실제 토큰으로 보정 + llm_run 메타. 정산 때 안전 전환·동의 철회가 보이면 결과를 버리고 LLMBlocked.
  스키마 오류(LLM_BAD_OUTPUT)만 settings.LLM_SCHEMA_RETRIES(2)회 다시. VERDICT 는 교정 호출까지 합쳐 한 단계에 요청 VERDICT_MAX_REQUESTS(2)번 (RequestQuota). 타임아웃·거절·한도는 재시도하지 않는다 (HTTP 재시도는 SDK 몫).

토큰 추정(예약): 글자 수 / 2 (한국어는 토큰당 1~2자 안팎이라 보수적) + max_tokens x LLM_OUTPUT_ESTIMATE_RATIO(기본 0.5). VERDICT 는 max_tokens 전액.

이름 가림의 한계: '김민수 씨', '민수님' 꼴은 [이름] 으로, '성+이름+사람 조사' 꼴은 residual 이 [이름] 으로 바꾸고(일반 명사+님은 오탐할 수 있다),
  단 SOLO 비공개 호출은 사용자가 쓴 글로는 알 수 없는 '…는/가' 를 AI 가 지어 쓴 말로 보고 둔다 (pseudonym.model_words, 보내는 글·받는 글 같은 기준).
  그 뒤에 남은 흔한 이름(성 + 이름 사전)은 가명으로 바꾼다. 성 없는 이름·띄어 쓴 이름·외자·영문 이름·별명, 사전에 없는 이름의 일부 꼴은 그대로 나간다.
  모델이 가명을 서로 바꿔 쓰면 알아낼 수 없다 (판정 인용은 원문 대조로 걸러진다).

로그 규칙: 사연 글·프롬프트·응답은 어디에도 남기지 않는다. 로그에는 목적·사연 id·코드·토큰 수·마스킹 유형만.
처리기 예외 위생은 cases/handlers.case_job 이 맡는다.
"""

from __future__ import annotations

import logging
import math
import re

from django.conf import settings
from pydantic import BaseModel, ValidationError

from cases import consent_notice as cn
from cases import safety_gate
from cases.llm import _get_gateway, inputs, ledger, pseudonym, residual
from cases.llm import gateway as g
from cases.llm.prompts import SPECS, VERDICT_CONCISE_RETRY, name_note

log = logging.getLogger(__name__)

_NAME = re.compile(
    r"(?<![가-힣])([가-힣]{2,4})\s?(씨|님)(?=(?:은|는|이|가|을|를|께서|께|에게|한테|도|의|과|와|랑|하고|만|들)?(?![가-힣]))"
)
_NOT_NAME = frozenset(
    "선생님 사장님 부모님 어머님 아버님 할머님 할아버님 형님 누님 교수님 팀장님 대표님 고객님 사모님 목사님 신부님 스님 "
    "하느님 하나님 부처님 아저씨 아가씨 마음씨 말씨 솜씨 글씨 날씨 "
    "조교님 간호사님 의사님 기사님 매니저님 점장님 실장님 과장님 부장님 차장님 대리님 사원님 원장님 관리자님".split()
)
NAME_PLACEHOLDER = "[이름]"
REMOVED = "[삭제됨]"
VERBATIM_LEN = 80
_STEP = re.compile(r"^[A-Z0-9_]{1,20}$")


def mask_names(text: str) -> tuple[str, int]:
    n = 0

    def sub(m: re.Match) -> str:
        nonlocal n
        if m.group(1) + m.group(2) in _NOT_NAME:
            return m.group(0)
        n += 1
        return NAME_PLACEHOLDER

    return _NAME.sub(sub, text), n


def _mask_text(s: str) -> tuple[str, list[str]]:
    out, types = safety_gate.mask_pii(s)
    out, n = mask_names(out)
    return out, ([*types, "NAME"] if n else types)


def _mask_residual_names(s: str, keep=None) -> tuple[str, list[str]]:
    out, n = residual.mask_names(s, NAME_PLACEHOLDER, keep)
    return out, (["NAME"] if n else [])


def _walk(obj, types: list[str], fn=_mask_text):
    if isinstance(obj, str):
        out, t = fn(obj)
        types.extend(x for x in t if x not in types)
        return out
    if isinstance(obj, dict):
        return {k: _walk(v, types, fn) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_walk(v, types, fn) for v in obj]
    return obj


def _mask_all(obj, types: list[str], keep=None):
    """전송 직전의 두 가림(개인정보·씨/님 → residual 의 이름꼴)을 같은 순서로 한 사본. 검사(PII_REMAINING)는 하지 않는다."""
    return _walk(_walk(obj, types), types, lambda s: _mask_residual_names(s, keep))  # 이름꼴은 막지 않고 가린다 (오탐으로 멀쩡한 사연이 실패하지 않게)


def masked_copy(obj, keep=None):
    """보내지 않는 글(저장된 원문)을 보낸 글과 같은 방식으로 가린 사본. 이름 찾기와 비교 복사 검사에 쓴다."""
    return _mask_all(obj, [], keep)


def sanitize_payload(payload: dict, keep=None) -> tuple[dict, list[str]]:
    """(마스킹된 payload, 이번에 새로 마스킹한 유형). 멱등이 아니거나 독립 탐지기에 걸리면 LLMBlocked('PII_REMAINING')."""
    types: list[str] = []
    out = _mask_all(payload, types, keep)
    if _walk(out, []) != out:
        raise g.LLMBlocked("PII_REMAINING")
    found = residual.find_residual(out, keep)
    if found:
        log.warning("llm send boundary blocked residual=%s", ",".join(found))  # 유형만
        raise g.LLMBlocked("PII_REMAINING")
    return out, types


# VERDICT 는 출력 상한 전액을 예약한다 (전역 비율은 그대로): 절반만 잡으면 긴 응답의 정산이 예산을 넘기거나 다음 예약이 뒤늦게 거절된다 (r2)
FULL_OUTPUT_PURPOSES = frozenset({g.VERDICT})
# VERDICT 한 단계의 모델 요청 총 상한: 스키마 재시도·절단 재시도·근거 교정 호출이 함께 나눠 쓴다
VERDICT_MAX_REQUESTS = 2


class RequestQuota:
    """한 판정 단계에서 쓸 수 있는 모델 요청 수. 단계(pipeline.step_verdict)가 하나 만들어 첫 호출과 교정 호출에 같이 넘긴다.
    truncated: 직전 요청이 출력 상한에서 잘렸다 → 다음 요청에는 '더 간결하게' 지시를 덧붙인다."""

    def __init__(self, limit: int = VERDICT_MAX_REQUESTS):
        self.left = limit
        self.truncated = False


def estimate_tokens(system: str, payload: dict, max_tokens: int, output_ratio: float | None = None) -> int:
    import json

    chars = len(system) + len(json.dumps(payload, ensure_ascii=False))
    ratio = float(getattr(settings, "LLM_OUTPUT_ESTIMATE_RATIO", 0.5)) if output_ratio is None else output_ratio
    return math.ceil(chars / 2) + math.ceil(max_tokens * ratio)


_DUAL_WORST: dict[str, int] = {}


def _worst_payloads() -> dict[str, dict]:
    """DUAL 입력의 최대 크기 payload (필드 상한을 모두 채운 것). 예산 계산용."""
    f = {"event": "가" * 3000, "own_view": "가" * 2000, "partner_view": "가" * 2000, "background": "가" * 2000}
    side = {**f, "question": "가" * 500}
    return {
        g.SAFETY_CHECK: {"statement": {**side, "title": "가" * 100, "relationship": "가" * 100}, "rule_hints": ["SELF_HARM"] * 7},
        g.COMPARE: {"a": f, "b": f},
    }


def dual_worst_estimates() -> dict[str, int]:
    """DUAL 시도 한 번이 예약하는 토큰 추정치의 최댓값 (안전 검사 · 비교). 최대 크기 입력과 각 목적의 max_tokens 로 계산한다."""
    if not _DUAL_WORST:
        pl = _worst_payloads()
        for purpose, key in ((g.SAFETY_CHECK, g.SAFETY_CHECK_DUAL), (g.COMPARE, g.COMPARE)):  # 이름 표기 안내가 붙는 경우가 최댓값
            _DUAL_WORST[purpose] = estimate_tokens(SPECS[key].system + name_note(purpose), pl[purpose], SPECS[key].max_tokens)
    return dict(_DUAL_WORST)


# DUAL 한 사연의 시도 상한(ledger.DUAL_ATTEMPT_CAP = 10) 중 안전 검사에 쓸 수 있는 최대와 비교에 쓸 수 있는 최대 (예약 합 추정을 이 둘로 가정한다)
DUAL_SAFETY_ATTEMPTS, DUAL_COMPARE_ATTEMPTS = 6, 4


def dual_token_budget() -> int:
    """DUAL 사연의 token_budget: 안전 6회·비교 4회 기준 예약 추정 = 안전 검사 시도 6 × 최대 추정 + 비교 시도 4 × 최대 추정 (+15% 여유: 마스킹이 글자를 늘리는 경우).
    예약은 tokens_used + 추정 ≤ 예산일 때만 되므로, 시도 상한(10)과 이 예산 중 먼저 닿는 쪽이 호출을 막는다. 실제 사용량은 정산이 줄인다.
    시도 상한 10 은 목적 구분 없는 게이트웨이 예약 총합이다(COMPARE 만으로도 단계·스키마 재시도로 5번까지 갈 수 있다). SDK 내부 HTTP 재시도는 세지 못하고, 글자 수 기반 추정은 실제 사용량과 다를 수 있다 (출시 전 실측: DEFERRED #67)."""
    w = dual_worst_estimates()
    return math.ceil((DUAL_SAFETY_ATTEMPTS * w[g.SAFETY_CHECK] + DUAL_COMPARE_ATTEMPTS * w[g.COMPARE]) * 1.15)


def can_send(case_id: int) -> bool:
    """처리기가 '조용히 끝낼지' 판단하는 사전 조건 검사 (사연 있음 + 안전 전환 아님 + 동의). 잠금·예약 없음."""
    from django.db import connection

    with connection.cursor() as cur:
        cur.execute(
            "SELECT status <> 'SAFETY_REDIRECT' AND " + cn.live_consent_sql("CASE_AI_PROCESSING", "author_id") + " FROM relation_case WHERE id = %s",
            [case_id],
        )
        row = cur.fetchone()
    return bool(row and row[0])


# ---------------------------------------------------------------- 출력 위생
def _grams(texts: list[str]) -> set[str]:
    grams: set[str] = set()
    for t in texts:
        t = " ".join(t.split())
        for i in range(0, max(0, len(t) - VERBATIM_LEN + 1)):
            grams.add(t[i : i + VERBATIM_LEN])
    return grams


def _copies_input(out_strings: list[str], grams: set[str]) -> bool:
    for t in out_strings:
        t = " ".join(t.split())
        for i in range(0, max(0, len(t) - VERBATIM_LEN + 1)):
            if t[i : i + VERBATIM_LEN] in grams:
                return True
    return False


def _clean_text(s: str, keep=None) -> tuple[str, list[str]]:
    out, types = _mask_text(s)
    out, n = residual.mask_names(out, NAME_PLACEHOLDER, keep)  # 이름꼴은 가리고, 그 밖의 잔존 신호(숫자·@·URL·SNS)만 통째로 지운다
    if n and "NAME" not in types:
        types = [*types, "NAME"]
    if residual.signals(out, keep):
        return REMOVED, [*types, "RESIDUAL"]
    return out, types


def clean_output(res: g.LLMResult, input_strings: list[str], aliases: pseudonym.Aliases | None = None, keep=None) -> g.LLMResult:
    """출력 문자열을 마스킹하고(잔존 신호가 있으면 [삭제됨]) 입력 원문 80자 이상 통째 복사는 LLM_BAD_OUTPUT 으로 거른다.
    aliases: 이번 시도에 가명을 씌워 보냈으면 그 대응표. 가명 글을 그대로 베꼈는지 먼저 보고(가명 중간에서 잘린 복사도 잡는다), 가명을 되돌린 뒤 검사한다."""
    def bad(detail: str):
        return g.LLMError(g.LLM_BAD_OUTPUT, res.input_tokens, res.output_tokens, res.model, detail)

    raw = res.data.model_dump() if isinstance(res.data, BaseModel) else res.data
    if aliases:
        if _copies_input(list(residual.strings_of(aliases.tighten(raw))), _grams(aliases.hide(input_strings))):
            raise bad(g.DETAIL_COPY) from None
        raw = aliases.reveal(raw)
    if _copies_input(list(residual.strings_of(raw)), _grams(input_strings)):
        raise bad(g.DETAIL_COPY) from None
    types: list[str] = []
    cleaned = _walk(raw, types, lambda s: _clean_text(s, keep))
    if isinstance(res.data, BaseModel):
        try:
            res.data = type(res.data).model_validate(cleaned)
        except ValidationError:  # 마스킹 뒤 스키마 불일치
            raise bad(g.DETAIL_SCHEMA) from None
    else:
        res.data = cleaned
    res.output_masked = types
    return res


# ---------------------------------------------------------------- 진입점
_STATUS = {g.LLM_BAD_OUTPUT: "SCHEMA_ERROR", g.LLM_TIMEOUT: "TIMEOUT"}


def call_llm(
    purpose: str,
    case_id: int,
    step: str | None = None,
    extra: dict | None = None,
    *,
    gateway: g.LLMGateway | None = None,
    max_tokens: int | None = None,
    dual_ver: int | None = None,
    solo_ver: int | None = None,
    quota: RequestQuota | None = None,
) -> g.LLMResult:
    """외부(또는 가짜) LLM 호출. 오류는 LLMBlocked / LLMError(코드만) / ApiError(CASE_BUDGET_EXCEEDED).
    gateway·max_tokens 는 테스트용 주입 지점이다.
    quota: VERDICT 전용. 첫 호출과 교정 호출이 요청 수(VERDICT_MAX_REQUESTS)를 함께 쓴다. 없으면 이 호출 하나의 quota 를 만든다. 다른 목적에는 쓰지 않는다.
    dual_ver: 양측 진술(DUAL) 호출의 입력 버전. COMPARE 와 참여자별 안전 검사(extra={"side": "A"|"B"})는 반드시 주고, 그 밖의 호출은 주지 않는다.
    DUAL 호출은 모든 시도(스키마 재시도 포함) 직전에 ledger.reserve 가 양쪽 현재 동의·제재·차단·미종료·연결 확인·입력 버전과 시도 상한(COMPARE 는 READY·양쪽 SAFE 도)을 한 문장으로 확인하고,
    호출 뒤 ledger.settle 이 다시 확인해 어긋났으면 결과를 버린다 (LLMBlocked DUAL_NOT_SENDABLE). 저장 직전의 부모 행 잠금 재확인은 호출자(dual_pipeline)가 한다.
    solo_ver: SOLO 호출(안전 검사 자신 제외: 분석·질문·판정·코칭·공개 요약)이 쓰는 페이로드의 입력 버전. 호출자는 페이로드를 읽기 **전에** 본 input_ver 를 준다.
    모든 시도(스키마 재시도 포함) 직전에 ledger.reserve 가 부모 행을 잠근 뒤 input_ver = safety_ver = solo_ver > 0 을 다시 확인한다 — 어긋나면 모델을 부르지 않고
    LLMBlocked(INPUT_VERSION_CHANGED) (모델 오류 아님, 호출자가 최신 상태에 맞춰 이어간다). 저장 시점 검사만으로는 이미 나간 글을 되돌릴 수 없다 (PR #13 #2).
    None 이면 버전 확인을 하지 않는다 (안전 검사 자신, 직접 호출하는 테스트·평가)."""
    is_dual = purpose == g.COMPARE or bool((extra or {}).get("side"))
    if is_dual != (dual_ver is not None):
        raise g.LLMBlocked("EXTRA_INVALID")  # DUAL 호출에 입력 버전이 없거나, SOLO 호출에 입력 버전이 왔다
    if solo_ver is not None and (is_dual or purpose == g.SAFETY_CHECK or solo_ver <= 0):
        raise g.LLMBlocked("EXTRA_INVALID")  # solo_ver 는 안전 검사가 아닌 SOLO 호출의 확인된 버전(> 0)만
    spec = SPECS[g.SAFETY_CHECK_DUAL if is_dual and purpose == g.SAFETY_CHECK else purpose]
    if step is not None and not _STEP.match(step):
        raise g.LLMBlocked("EXTRA_INVALID")
    if getattr(settings, "LLM_BACKEND", "fake") == "claude" and cn.is_draft() and not cn.draft_send_allowed():
        raise g.LLMBlocked("NOTICE_NOT_FINAL")  # 고지문이 확정되기 전에는 실제 외부 AI 로 보내지 않는다
    gateway = gateway or _get_gateway()
    max_tokens = max_tokens or spec.max_tokens
    attempts = 1 + max(0, int(getattr(settings, "LLM_SCHEMA_RETRIES", 2)))
    if purpose != g.VERDICT:
        quota = None
    else:
        quota = quota or RequestQuota()
        if quota.left <= 0:
            raise g.LLMError(g.LLM_BAD_OUTPUT)  # 남은 요청이 없다: 모델을 부르지 않는다 (호출자가 quota.left 를 먼저 본다)
        attempts = min(attempts, quota.left)

    for attempt in range(1, attempts + 1):
        raw = inputs.build_payload(purpose, case_id, extra)
        texts = inputs.user_texts(purpose, case_id, extra)
        keep = None if texts is None else pseudonym.model_words(texts)
        payload, masked = sanitize_payload(raw, keep)
        if masked:  # 접수 단계 마스킹을 빠져나온 것이 있었다는 신호. 유형만 남긴다
            log.warning("llm send boundary re-masked purpose=%s case=%s types=%s", purpose, case_id, ",".join(masked))
        system = spec.system + VERDICT_CONCISE_RETRY if quota and quota.truncated else spec.system
        stored = inputs.name_sources(purpose, case_id, extra)  # 원문과, 가린 뒤에만 보이는 이름꼴을 찾을 가린 사본
        aliases = pseudonym.build([raw, payload], [*stored, *masked_copy(stored, keep)])  # 시도마다 새로 (저장하지 않는다)
        wire = payload
        if aliases:
            wire = aliases.hide(payload)
            if aliases.leaks(wire):
                log.warning("llm send boundary blocked residual=%s", "NAME")  # 유형만
                raise g.LLMBlocked("PII_REMAINING")
            if wire != payload:
                system += name_note(purpose)
        est = estimate_tokens(system, wire, max_tokens, 1.0 if purpose in FULL_OUTPUT_PURPOSES else None)
        budgeted = purpose not in g.UNBUDGETED or is_dual  # DUAL 은 안전 검사 둘과 비교를 한 예산(+시도 상한)에 센다
        ledger.reserve(case_id, est if budgeted else 0, dual_ver, compare=purpose == g.COMPARE, solo_ver=solo_ver)  # 매 시도마다 사연·동의·예산(DUAL 은 양쪽 조건·시도 상한)을 다시 본다
        in_strings = list(residual.strings_of(payload))
        if quota:  # 예약이 된 요청만 센다 (예약에서 막히면 모델을 부르지 않는다)
            quota.left -= 1
        try:
            out = gateway.run(purpose, case_id, system, wire, spec.schema, max_tokens)
            literal = None
            if purpose in (g.VERDICT, g.COMPARE):  # 가리기 전 출력: 호출자가 인용·복사를 확인한다
                literal = out.data.model_dump() if isinstance(out.data, BaseModel) else out.data
            res = clean_output(out, in_strings, aliases, keep)
        except g.LLMError as e:
            known = (e.input_tokens + e.output_tokens) > 0
            ledger.settle(case_id, purpose, e.model or getattr(settings, "LLM_MODEL", ""), spec.version, est,
                          e.input_tokens, e.output_tokens, known, _STATUS.get(e.code, "ERROR"), None, budgeted,
                          error_detail=e.detail if e.code == g.LLM_BAD_OUTPUT else None, dual_ver=dual_ver)
            log.warning("llm failed purpose=%s case=%s code=%s detail=%s attempt=%s", purpose, case_id, e.code, e.detail, attempt)
            if quota:
                quota.truncated = e.detail == g.DETAIL_TRUNCATED
            if e.code == g.LLM_BAD_OUTPUT and attempt < attempts:
                continue
            raise g.LLMError(e.code, e.input_tokens, e.output_tokens, e.model, e.detail) from None
        except Exception:  # noqa: BLE001  게이트웨이 구현이 규칙을 어겨도 원문이 새지 않게 코드로만
            ledger.settle(case_id, purpose, "", spec.version, est, 0, 0, False, "ERROR", None, budgeted, dual_ver=dual_ver)
            log.warning("llm failed purpose=%s case=%s code=%s attempt=%s", purpose, case_id, g.LLM_UNAVAILABLE, attempt)
            raise g.LLMError(g.LLM_UNAVAILABLE) from None
        blocked = ledger.settle(case_id, purpose, res.model, spec.version, est, res.input_tokens, res.output_tokens,
                                True, "OK", res.latency_ms, budgeted, dual_ver=dual_ver)
        log.info("llm ok purpose=%s case=%s in=%s out=%s ms=%s", purpose, case_id, res.input_tokens, res.output_tokens, res.latency_ms)
        if blocked:  # 호출 중 안전 전환·동의 철회·삭제: 결과를 쓰지 않는다 (토큰은 이미 정산)
            err = g.LLMBlocked(blocked)
            if is_dual and purpose == g.SAFETY_CHECK:
                err.late_risks = list(getattr(res.data, "risks", None) or [])  # 종류만 (DUAL B 자해 알림용). 호출한 쪽이 조건을 다시 확인해서만 쓴다
            raise err
        res.masked = masked
        if literal is not None:
            tight, revealed = (aliases.tighten(literal), aliases.reveal(literal)) if aliases else (literal, literal)
            res.unmasked = g.Unmasked(wire, literal, tight, revealed)
        if purpose in (g.PUBLIC_SUMMARY, g.COMPARE):  # 저장 전에 이름을 '아무개' 로 바꿀 호출자만 대응표를 받는다
            res.aliases = aliases
        if quota:
            quota.truncated = False
        return res
    raise g.LLMError(g.LLM_BAD_OUTPUT)  # 도달하지 않음
