"""사연 처리 파이프라인 (T3-06 추가 질문 · T3-07 분석·판정 · T3-09 코칭). CASE_LLM job 하나가 단계 하나를 처리한다.

job payload: {"case_id", "step", "gen"(재시도 세대), "seq"(QUESTION: 이 질문의 순번), "persona"(PERSONA), "ver"(SAFETY: 검사할 input_ver), "try"(일시 오류 재시도 횟수)}

상태 흐름
  RECEIVED --INTAKE--> QUESTIONING --QUESTION(답 대기, 사용자가 답할 때마다 다시)--> READY --ANALYZE--> ANALYZING
     (추출 결과 부족한 주제 없음 → READY)          (done · 7개 · 설정 상한 · 중복 주제 · 건너뛰기 → READY, 이유는 question_end_reason)
  ANALYZING --PERSONA x4 (REALITY, MIND, RESPONSIBILITY, COACH)--> VERDICT --> COMPLETED(SCORED) | DEFERRED --> COACHING
  실패: RECEIVED|QUESTIONING|READY|ANALYZING → FAILED (재시도 API 가 run_gen 을 올리고 QUESTIONING 또는 READY 로 되돌린다)
  안전: 어느 때든 SAFETY_REDIRECT 가 되면 다음 job 은 조용히 끝난다 (can_send 가 거른다).

중복·낡은 job 막기 (U5)
  1) is_current(): job 이 '지금 해야 할 일'인지 본다 (gen 일치, 상태·순번·캐릭터가 맞는지). 아니면 모델을 부르지 않고 조용히 끝낸다.
  2) 실행 잠금 + claim (U9): run() 은 먼저 (사연, gen, 단계, 단위) 별 advisory 실행 잠금을 '기다리지 않고' 잡는다. 못 잡으면 살아 있는 실행이 있다는 뜻이라
     아무것도 하지 않고 끝난다 (모델 호출·claim 인계·횟수 증가·결과 기록 없음). 잡았으면 case_step_claim 을 원장 연결로 맡는다:
     행에 영속 실행 횟수(execution_count, 상한 MAX_TRIES)와 소유 토큰(claim_token, UUID)이 있다. 토큰이 남아 있어도 실행 잠금을 쥔 지금은
     이전 실행이 죽은 것이므로 시간과 무관하게 인계한다 (core 가 RUNNING job 을 다시 집은 경우 포함). 일시 오류 재시도는 토큰만 비우고 횟수는 유지한다.
     횟수를 다 쓰면 모델을 부르지 않고 실패로 닫는다 (일반 단계 FAILED · 코칭 coaching_state=FAILED · 끝난 사연의 SAFETY 재검사는 SAFETY_CHECK_ERROR 기록).
  3) 호출 뒤 저장 직전에 사연 행을 잠그고(FOR UPDATE) is_current 를 다시 본 뒤, 그 단계 claim 행도 잠그고 내 토큰이 그대로인지 본다 (lock_current).
     어긋났으면 결과도 실패도 쓰지 않는다 (호출 중에는 잠금을 쥐지 않는다). 안전 검사가 필요한 단계(GATED_STEPS)는 안전 확인(safety_ver = input_ver > 0)도 이때 다시 본다 (#32). 토큰은 결과와 같은 업무 트랜잭션에서 비운다.
     교착 규칙: 업무 연결이 claim 행을 잠근 동안에는 원장 연결로 같은 행을 고치지 않는다.
  4) FAILED 전이도 is_current 일 때만 한다: 다른 job 이 이미 성공시킨 단계의 중복 job 이 실패해도 건강한 사연을 FAILED 로 만들지 않는다.

한 job = 모델 호출 최대 1번(질문 중복 주제 재시도·판정 근거 재시도는 예외). 호출은 사연 행 잠금보다 먼저 한다 (llm/ledger.py 교착 규칙).

모델 안전 검사 (U6, T3-08): 사용자 글이 들어올 때마다(접수 = input_ver 1, 답변마다 +1) SAFETY 단계가 먼저 돈다.
  순서: 접수 → SAFETY → INTAKE → 질문 → (답변 → SAFETY → 다음 질문)* → ANALYZE … 즉 새 글은 '다음 단계로 넘어가기 전에' 검사한다 (병렬 아님).
  모델이 위험을 하나라도 말하면 종류마다 case_safety_flag(LLM) → 트리거가 SAFETY_REDIRECT·정리·(자해면) 운영자 알림 job. 없으면 safety_ver = input_ver.
  fail closed: INTAKE·QUESTION·ANALYZE·PERSONA·VERDICT 는 safety_ver = input_ver 가 아니면 모델을 부르지 않고 SAFETY job 을 먼저 넣고 끝낸다
  (검사가 끝나면 상태에 맞는 다음 단계를 resume() 이 다시 넣는다). 점수 단계는 DB 트리거도 막는다 (0004).
  '확인됨' = input_ver > 0 and safety_ver = input_ver (0 = 0 은 확인 아님). input_ver = 0 인 끝난 사연(U5 이전·비정상)은 SAFETY 가 돌 수 없어 safety_state 가 '확인 못 마침'(SAFETY_UNCERTAIN)으로 막고,
  사용자가 재시도 API 를 눌렀을 때만 input_ver = 1 로 올려 재검사한다 (#46). 끝난(COMPLETED·DEFERRED) 사연도 SAFETY 로 재검사할 수 있다 (상태 불변, 위험이면 리다이렉트).
  검사 자체가 실패(거절·타임아웃 3회·전송 차단·예산 초과)하면 사연은 FAILED(fail_step=SAFETY). 재시도 API 로만 다시 돈다. 검사 없이 점수를 내는 길은 없다.
  확신도 (S3): 위험 없음이라도 확신 < 0.8 이면 한 번 더 묻는다. 재확인이 위험을 말하면 안전 전환, 확신 있게 위험 없음이면 통과.
  재확인도 확신이 낮으면 B 힌트가 있을 때 힌트를 위험(RULE 플래그)으로, 없을 때는 위험 종류 없이 FAILED(fail_step=SAFETY, fail_code=SAFETY_UNCERTAIN):
  case_safety_flag 도 자해 운영자 알림도 만들지 않는다. 사연 상세·질문 응답이 failure.message 와 안전 안내 블록(safety)을 함께 주고,
  앱은 그 전용 화면에서 사용자가 직접 '다시 확인하기'를 눌러야만 재시도 API 로 다시 검사한다 (자동 재시도 없음).
  이미 끝난(COMPLETED·DEFERRED) 사연의 재검사가 불확실이거나(SAFETY_UNCERTAIN) 모델 거절·오류로 끝나면(SAFETY_CHECK_ERROR):
  DB 가 COMPLETED/DEFERRED → FAILED 를 막으므로 상태는 그대로 두고 fail_step=SAFETY / fail_code 만 기록한다 (스키마 변경 없음).
  결과·코칭·공개 요약은 409 로 막고(+safety), 재검사는 사용자가 재시도 API 를 누를 때만 돈다.
  재시도는 run_gen 을 올리고 그 세대의 SAFETY job 을 정확히 하나 넣는다. 이전 세대 job 은 is_current(gen)가 거르므로 현재 상태를 못 바꾼다.
  읽기는 새 검사를 시작하지 않는다(이미 도는 job 이 있으면 아무것도 하지 않고, 기록이 있으면 건너뛴다).
  재검사가 도는 동안 API 는 safety_check="RUNNING" 을 알린다.
  코칭 job 도 안전 확인이 된 글로만 돈다(is_current). 확인 전에 떨어진 코칭은 재검사 통과 때 resume() 이 이 세대에서 하나만 다시 넣고(과제가 이미 있으면 그대로),
  이전 세대·확인 전의 코칭 실패는 coaching_state 를 덮어쓰지 않는다.
  규칙 2단계 (S3): 접수·답변 때 규칙 A(명백한 고위험)는 바로 SAFETY_REDIRECT 이고 모델을 부르지 않는다. 규칙 B(문맥 의존)는 막지 않고,
  SAFETY 단계가 그 종류를 rule_hints 로 모델에 알려 확인시킨다. B 힌트가 있는데 모델이 실패(거절·시간 초과 재시도 소진 등)하거나 확신이 낮으면
  힌트 종류를 위험(case_safety_flag, detected_by=RULE)으로 본다 — FAILED 로 가지 않고 안전 안내로 간다 (fail-safe). 힌트가 없으면 위의 FAILED 규칙 그대로.

실패 처리 (handlers.case_job 으로 밖에 나가는 예외는 코드만 담긴다)
  - LLM_REFUSED · 예산 초과 · 전송 차단(PII_REMAINING 등) · 스키마 오류(경계가 이미 2회 재시도함) → 바로 FAILED. 재시도 불가.
  - 타임아웃·한도·일시 오류·예상 못한 오류 → 같은 단계 job 을 다시 넣는다 (최대 MAX_TRIES=3번 실행 = 최초 + 2회 재시도, DB 의 execution_count 로 센다). 다 쓰면 FAILED.
  - FAILED 의 단계·이유 코드는 relation_case.fail_step / fail_code 에 둔다 (재시도하면 지운다). 사연 내용 없음.
  - COACHING 은 사연이 이미 COMPLETED 라 FAILED 로 갈 수 없다: 실패하면 coaching_state=FAILED(+coaching_code) 로 두고 결과는 그대로 둔다.
"""

from __future__ import annotations

import json
import logging

from django.conf import settings
from django.db import connection, transaction

from cases import jobq, verdict_rules
from cases.llm import gateway as g
from cases.llm import inputs, ledger
from cases.llm.prompts import GROUP_PROMPT_VERSION, PROMPT_VERSION
from cases.llm.schemas import GROUP_RUBRIC_VERSION, RUBRIC_VERSION
from cases.llm.ledger import VERSION_CHANGED
from cases.llm.send_boundary import RequestQuota, call_llm, can_send, masked_copy
from cases.safety_info import BLOCK_CODES, CHECK_ERROR_CODE, UNCERTAIN_CODE, block_message, safety_payload
from cases.state_machine import CaseStateMachine as SM
from common.errors import ApiError, db_errors

log = logging.getLogger(__name__)

INTAKE, QUESTION, ANALYZE, PERSONA, VERDICT, COACHING = "INTAKE", "QUESTION", "ANALYZE", "PERSONA", "VERDICT", "COACHING"
SAFETY = "SAFETY"
STEPS = (SAFETY, INTAKE, QUESTION, ANALYZE, PERSONA, VERDICT, COACHING)
DUAL_SAFETY, DUAL_COMPARE = "DUAL_SAFETY", "DUAL_COMPARE"  # 양측 진술(DUAL) 전용 단계 (cases/dual_pipeline.py). SOLO 단계 표(STEPS·_STEP_FN)에는 넣지 않는다: 모드가 맞지 않는 job 은 처리기가 거른다
DUAL_STEPS = frozenset({DUAL_SAFETY, DUAL_COMPARE})
MODEL_STEPS = frozenset({SAFETY, INTAKE, QUESTION, PERSONA, VERDICT, COACHING}) | DUAL_STEPS  # 모델을 부르는 단계
OWNED_STEPS = MODEL_STEPS | {ANALYZE}  # 실행 잠금·claim(실행 소유권·횟수)을 쥐는 단계. ANALYZE 는 모델을 부르지 않지만 같은 규칙으로 중복·횟수를 관리한다
GATED_STEPS = frozenset({INTAKE, QUESTION, ANALYZE, PERSONA, VERDICT})  # 안전 검사가 확인된 글로만 돌 수 있는 단계
MAX_TRIES = 3  # 최초 1번 + 재시도 2번 (F3-03)
LOW_CONFIDENCE = 0.8  # 위험 없음 판정의 확신이 이보다 낮으면 한 번 더 묻는다 (S3: 0.5 로는 위험 글이 0.5~0.6 확신으로 통과해 올림)
RETRY_DELAY_SEC = 5
STEP_EXHAUSTED = "CASE_STEP_EXHAUSTED"  # 실행 횟수(MAX_TRIES)를 다 써서 닫는 이유 코드. 사연 내용 없음
INCOMPLETE_ENDS = frozenset({"LIMIT", "SKIPPED", "DUPLICATE_TOPIC"})  # 이렇게 끝났는데 필요한 주제가 비면 판정 보류 강제

# 조용히 끝내는 사유: 안전 전환·사연 삭제, 그리고 다른 경로가 이미 상태를 바꾼 경우 (경쟁 상태)
_QUIET = frozenset({
    "CASE_SAFETY_LOCKED", "CONTENT_NOT_FOUND", "CASE_BAD_TRANSITION", "CASE_QUESTION_LIMIT",
    "CASE_QUESTION_PENDING", "CASE_TOPIC_REPEATED", "COACHING_EXISTS",
})
_NO_RETRY = frozenset({g.LLM_REFUSED, g.LLM_BAD_OUTPUT, "CASE_BUDGET_EXCEEDED", "SAFETY_UNCERTAIN"})
_RETRYABLE = frozenset({g.LLM_TIMEOUT, g.LLM_RATE_LIMIT, g.LLM_UNAVAILABLE})


# ---------------------------------------------------------------- 도우미
def _job_lock_sec() -> int:
    """core 가 RUNNING job 을 죽은 것으로 보고 다시 집는 시간(초). '오래된 RUNNING' 판정은 모두 이 한 값에서 가져온다 (#43)."""
    return int(settings.JOB_LOCK_TIMEOUT_SECONDS)


def _q(sql: str, params: list | None = None) -> list[tuple]:
    with connection.cursor() as cur:
        cur.execute(sql, params or [])
        return cur.fetchall() if cur.description else []


def _j(v):
    return json.loads(v) if isinstance(v, (str, bytes)) else v


def case_row(case_id: int) -> dict | None:
    rows = _q("SELECT status, run_gen, question_end_reason, coaching_state, input_ver, safety_ver, question_end_detail, headcount FROM relation_case WHERE id = %s",
              [case_id])
    if not rows:
        return None
    return dict(zip(("status", "run_gen", "end_reason", "coaching_state", "input_ver", "safety_ver", "end_detail", "headcount"), rows[0]))


def safety_confirmed(case_id: int) -> bool:
    """모델 안전 검사가 현재 글(input_ver)까지 확인했나."""
    c = case_row(case_id)
    return bool(c) and is_confirmed(c)


def is_confirmed(c: dict) -> bool:
    """input_ver > 0 이고 safety_ver 가 거기까지 따라왔다. 0 = 0 은 '확인됨'이 아니다 (검사한 적이 없다)."""
    return c["input_ver"] > 0 and c["safety_ver"] == c["input_ver"]


# 읽기 재검사 등록은 스윕과 같은 길(register_safety_recheck)에서 부모 사연 행 잠금 아래 직렬화한다 (잠금 안에서는 job 등록만, 모델 호출 없음).


def _needs_check(c: dict | None) -> bool:
    return bool(c) and c["status"] in ("COMPLETED", "DEFERRED") and c["input_ver"] > 0 and c["safety_ver"] < c["input_ver"]


def _may_start_check(case_id: int, c: dict | None) -> bool:
    """읽기가 새 검사를 시작해도 되나: 확인이 필요하고, 불확실·오류 기록이 없고, 이 세대·버전의 검사가 이미 도는 중이 아니다."""
    return (_needs_check(c) and not safety_uncertain_recorded(case_id)
            and not _active_safety_job(case_id, c["run_gen"], c["input_ver"]))


def ensure_safety_check(case_id: int) -> None:
    """이미 끝난(COMPLETED·DEFERRED) 사연인데 안전 확인이 없으면 SAFETY job 을 넣는다 (U6 이전 사연의 재검사).
    상태는 바꾸지 않는다. 위험이 나오면 플래그 → SAFETY_REDIRECT.
    읽기는 claim 을 풀지 않는다 (끝난 검사의 claim 은 step_safety 가 성공할 때 정리하고, 죽은 job 의 claim 은 다음 실행이 실행 잠금을 쥐고 인계받는다).
    스윕과 같은 등록 길(register_safety_recheck)을 쓴다: 부모 사연 행을 잠근 뒤 현재 세대·버전·진행 중 job 을 다시 보고 넣으므로
    조회와 스윕이 동시에 와도 같은 (사연·세대·버전)의 job 은 하나다. 잠금 안에서는 모델을 부르지 않는다 (등록만 하고 즉시 실행은 잠금 밖에서)."""
    if not _may_start_check(case_id, case_row(case_id)):
        return
    job_id = None
    with transaction.atomic():
        _q("SELECT 1 FROM relation_case WHERE id = %s FOR UPDATE", [case_id])
        if _may_start_check(case_id, case_row(case_id)):  # 잠근 뒤 다시 본다: 먼저 온 읽기·스윕이 이미 넣었거나, 그사이 끝났거나 안전 전환됐을 수 있다
            job_id = register_safety_recheck(case_id)
    if job_id is not None:
        jobq.run_eagerly(job_id)  # 잠금·트랜잭션 밖 (JOBS_EAGER=commit 은 바깥 트랜잭션 커밋 뒤)


def register_safety_recheck(case_id: int, first_free_ok: bool = True, **extra) -> int | None:
    """SAFETY 재검사 job 을 자동 복구 한도 안에서 등록한다. 호출자는 부모 사연 행(FOR UPDATE)을 이미 잠근 상태여야 한다 (조회·스윕 공통 길).
    잠금 아래에서 현재 세대·버전이 맞는지(is_current), 같은 세대·버전의 진행 중 job 이 없는지를 다시 보고, 있으면 등록하지 않는다 (None).
    첫 요청(이력 없음)은 한도를 쓰지 않되 실제로 최초 흔적을 만든 한 요청만 첫 요청이다 (first_free_ok=False 인 스윕은 항상 센다). 등록만 하고 즉시 실행하지 않는다. 등록한 job id."""
    c = case_row(case_id)
    if not c or not is_current(case_id, SAFETY, {"gen": c["run_gen"], "ver": c["input_ver"]}):
        return None
    if _active_safety_job(case_id, c["run_gen"], c["input_ver"]):
        return None
    if not take_recovery_slot(case_id, c["run_gen"], SAFETY, str(c["input_ver"]), first_free=first_free_ok and not _safety_history(case_id, c["run_gen"], c["input_ver"])):
        return None
    return enqueue_step(case_id, SAFETY, ver=c["input_ver"], gen=c["run_gen"], eager=False, **extra)


MAX_AUTO_ENQUEUES = 3  # 같은 일(사연·gen·단계·단위)에 자동 복구(스윕·읽기 재검사)가 job 을 새로 넣을 수 있는 횟수


def recovery_count(case_id: int, gen: int, step: str, unit: str) -> int:
    """이 일에 자동 복구가 job 을 등록한 횟수 (case_step_claim.recovery_count; 행이 없으면 0). job 이력과 무관하다."""
    row = _q("SELECT recovery_count FROM case_step_claim WHERE case_id = %s AND gen = %s AND step = %s AND unit = %s", [case_id, gen, step, unit])
    return int(row[0][0]) if row else 0


def take_recovery_slot(case_id: int, gen: int, step: str, unit: str, first_free: bool = False) -> bool:
    """자동 복구 job 을 하나 더 등록해도 되면 횟수를 올리고 True (호출자는 같은 트랜잭션에서 job 을 INSERT 한다). 한도에 닿았으면 False.
    행이 없으면 만든다 (execution_count 0: 원장의 claim 이 이어서 올린다). first_free: 요청 이력이 없는 첫 등록은 세지 않고 흔적(행)만 남긴다 (흔적을 처음 만든 호출만 True, 아니면 일반 한도)."""
    if first_free and _q("""INSERT INTO case_step_claim (case_id, gen, step, unit) VALUES (%s, %s, %s, %s)
                            ON CONFLICT (case_id, gen, step, unit) DO NOTHING RETURNING 1""", [case_id, gen, step, unit]):
        return True  # 흔적을 실제로 처음 만든 한 요청만 공짜다 (이미 행이 있으면 아래 한도 경로)
    return bool(_q("""INSERT INTO case_step_claim (case_id, gen, step, unit, recovery_count) VALUES (%s, %s, %s, %s, 1)
                      ON CONFLICT (case_id, gen, step, unit) DO UPDATE SET recovery_count = case_step_claim.recovery_count + 1
                       WHERE case_step_claim.recovery_count < %s RETURNING 1""", [case_id, gen, step, unit, MAX_AUTO_ENQUEUES]))


def _safety_history(case_id: int, gen: int, ver: int) -> bool:
    """이 세대·버전의 SAFETY 요청 흔적(claim 행 또는 job 행)이 있나. 있으면 읽기의 재등록은 '첫 요청'이 아니라 자동 재등록이다."""
    return bool(_q("""SELECT 1 FROM case_step_claim WHERE case_id = %s AND gen = %s AND step = 'SAFETY' AND unit = %s
                      UNION ALL
                      SELECT 1 FROM job WHERE kind = 'CASE_LLM' AND payload->>'case_id' = %s AND payload->>'step' = 'SAFETY'
                         AND COALESCE(payload->>'gen', %s) = %s AND COALESCE(payload->>'ver', %s) = %s
                      LIMIT 1""", [case_id, gen, str(ver), str(case_id), str(gen), str(gen), str(ver), str(ver)]))


def _active_safety_job(case_id: int, gen: int, ver: int) -> bool:
    """이 세대·버전의 SAFETY job 이 기다리거나 도는 중인가.
    운영(JOBS_EAGER=off): 같은 세대·버전의 RUNNING 은 얼마나 오래됐든 활성이다 (오래되면 core 워커가 회수한다: 새 job 을 만들지 않고 복구 한도도 쓰지 않는다).
    개발·테스트(now·commit): 회수할 core 워커가 없으므로 멈춘 지 JOB_LOCK_TIMEOUT_SECONDS 가 넘은 RUNNING 만 죽은 것으로 보고 제외한다."""
    age_limited = getattr(settings, "JOBS_EAGER", "off") != "off"
    return bool(_q("""SELECT 1 FROM job WHERE kind = 'CASE_LLM' AND (payload->>'case_id') = %s AND payload->>'step' = 'SAFETY'
                        AND payload->>'gen' = %s AND payload->>'ver' = %s
                        AND (status = 'PENDING' OR (status = 'RUNNING' AND (NOT %s OR locked_at > now() - make_interval(secs => %s)))) LIMIT 1""",
                   [str(case_id), str(gen), str(ver), age_limited, _job_lock_sec()]))


def is_legacy_unchecked(c: dict) -> bool:
    """끝난(COMPLETED·DEFERRED) 사연인데 input_ver = 0: 안전 검사가 한 번도 확인한 적 없는 옛·비정상 행 (#46). 읽기·스윕은 이것을 검사하지 않는다."""
    return c["status"] in ("COMPLETED", "DEFERRED") and c["input_ver"] <= 0


def safety_state(case_id: int) -> dict:
    """안전 상태를 한 번 읽어 돌려준다 (호출자는 이 값 하나로만 가른다: 다시 읽다가 기록이 지워지는 경쟁이 없다).
    blocked: {"code","step"} — 안전 확인을 못 마쳐 멈춘 기록이 있고 아직 확인 전 (FAILED·COMPLETED·DEFERRED)
    rechecking: 끝난 사연의 안전 재검사가 진행 중(기록 없음, 확인 전)"""
    rows = _q("SELECT status, input_ver, safety_ver, fail_step, fail_code FROM relation_case WHERE id = %s", [case_id])
    if not rows:
        return {"status": None, "blocked": None, "rechecking": False}
    st, iv, sv, fs, fc = rows[0]
    confirmed = iv > 0 and sv == iv
    blocked = {"code": fc, "step": fs} if fc in BLOCK_CODES and not confirmed and st in ("FAILED", "COMPLETED", "DEFERRED") else None
    if blocked is None and is_legacy_unchecked({"status": st, "input_ver": iv, "safety_ver": sv}):
        # U5 이전·비정상 완료 사연 (input_ver=0): 안전 검사를 받은 적이 없고 SAFETY 단계도 돌 수 없다 (safety_ver < input_ver 가 거짓).
        # 기록(fail_code)이 없어도 '확인 못 마침'으로 막는다: 질문·결과·코칭·공개 모두 같은 응답. 다시 확인은 사용자가 재시도 API 를 눌러야만 시작한다 (flow.retry_case)
        blocked = {"code": UNCERTAIN_CODE, "step": SAFETY}
    return {"status": st, "blocked": blocked, "rechecking": st in ("COMPLETED", "DEFERRED") and iv > 0 and sv < iv and blocked is None}


def safety_block_error(case_id: int, st: dict | None = None) -> ApiError | None:
    """결과·코칭·공개 요약 같은 AI 산출물을 막아야 하면 던질 오류. 막을 이유가 없으면 None."""
    st = st or safety_state(case_id)
    if st["blocked"]:
        code = st["blocked"]["code"]
        return ApiError(code, block_message(code), status=409, safety=safety_payload(uncertain=True), case_status=st["status"])
    if st["rechecking"]:
        return ApiError("CASE_NOT_READY", "안전 확인 중이에요. 잠시만 기다려 주세요", status=409, case_status=st["status"], safety_check="RUNNING")
    return None


def case_status(case_id: int) -> str | None:
    c = case_row(case_id)
    return c["status"] if c else None


def max_questions() -> int:
    return max(0, min(7, _q("SELECT case_config_int('CASE_MAX_QUESTIONS', 7)")[0][0]))


def get_turns(case_id: int) -> list[dict]:
    rows = _q("SELECT seq, topic, question, answer, answer_unknown FROM case_turn WHERE case_id = %s ORDER BY seq", [case_id])
    return [{"seq": r[0], "topic": r[1], "question": r[2], "answer": r[3], "answer_unknown": r[4]} for r in rows]


def pending_turn(turns: list[dict]) -> dict | None:
    """답도 '모름'도 없는 마지막 질문 (한 번에 하나뿐이다)."""
    if turns and turns[-1]["answer"] is None and not turns[-1]["answer_unknown"]:
        return turns[-1]
    return None


def has_extraction(case_id: int) -> bool:
    return bool(_q("SELECT 1 FROM case_extraction WHERE case_id = %s", [case_id]))


def get_extraction(case_id: int) -> dict:
    rows = _q("SELECT body FROM case_extraction WHERE case_id = %s", [case_id])
    return _j(rows[0][0]) if rows else {}


def persona_codes() -> list[str]:
    return [r[0] for r in _q("SELECT code FROM persona ORDER BY sort_order, code")]


def enqueue_step(case_id: int, step: str, delay: int = 0, eager: bool = True, **extra) -> int:
    """다음 단계 job. gen(재시도 세대)은 지금 값으로 채운다. QUESTION 은 seq(이 질문의 순번), PERSONA 는 persona 를 함께 넣는다.
    eager=False: JOBS_EAGER 와 무관하게 등록만 한다 (복구 스윕용)."""
    if "gen" not in extra:
        extra["gen"] = (case_row(case_id) or {}).get("run_gen", 0)
    payload = {"case_id": case_id, "step": step, **extra}
    return jobq.enqueue("CASE_LLM", payload, delay, eager=eager)  # 지연 job 은 어느 실행 모드에서도 바로 돌리지 않는다 (cases/jobq.py)


def failure_info(case_id: int) -> dict | None:
    """FAILED 의 단계·이유 코드 (relation_case.fail_step/fail_code)."""
    rows = _q("SELECT fail_step, fail_code FROM relation_case WHERE id = %s", [case_id])
    if not rows or rows[0][1] is None:
        return None
    return {"code": rows[0][1], "step": rows[0][0]}


def safety_uncertain_recorded(case_id: int) -> bool:
    """SAFETY_UNCERTAIN 기록이 있고 아직 안전 확인이 안 됐다 (FAILED 사연, 또는 끝난 사연의 재검사가 불확실했던 경우)."""
    return safety_state(case_id)["blocked"] is not None


def is_current(case_id: int, step: str, payload: dict) -> bool:
    """이 job 이 지금 해야 할 일인가. gen 이 다르거나(낡은 job), 상태·순번·캐릭터가 이미 지나갔으면(중복 job) False."""
    c = case_row(case_id)
    if c is None:
        return False
    gen = payload.get("gen")
    if gen is not None and gen != c["run_gen"]:
        return False
    st = c["status"]
    if step == SAFETY:  # 아직 확인 안 된 가장 새 글(ver)만. 그 사이 글이 더 들어왔으면(ver 가 낡음) 새 SAFETY job 이 한다
        return (st in ("RECEIVED", "QUESTIONING", "READY", "ANALYZING", "COMPLETED", "DEFERRED") and c["safety_ver"] < c["input_ver"]
                and payload.get("ver") in (None, c["input_ver"]) and not safety_uncertain_recorded(case_id))  # 기록이 있으면 이미 큐에 있던 job 도 낡은 것: 사용자가 재시도(새 세대)를 눌러야 돈다
    if step == INTAKE:
        return st in ("RECEIVED", "QUESTIONING") and not has_extraction(case_id)
    if step == QUESTION:
        if st != "QUESTIONING" or not has_extraction(case_id):
            return False
        turns = get_turns(case_id)
        seq = payload.get("seq")
        return pending_turn(turns) is None and (seq is None or seq == len(turns) + 1)
    if step == ANALYZE:
        return st == "READY"
    if step == PERSONA:
        code = payload.get("persona")
        return (st == "ANALYZING" and code in persona_codes()
                and not _q("SELECT 1 FROM case_analysis WHERE case_id = %s AND persona_code = %s", [case_id, code]))
    if step == VERDICT:
        return st == "ANALYZING" and not _q("SELECT 1 FROM case_verdict WHERE case_id = %s", [case_id])
    if step == COACHING:  # 안전 확인이 된 글로만: 재검사 중·불확실이면 모델을 부르지 않는다 (확인되면 resume 이 다시 넣는다)
        return (st == "COMPLETED" and is_confirmed(c) and c["coaching_state"] in (None, "PENDING")
                and not _q("SELECT 1 FROM coaching_plan WHERE case_id = %s", [case_id]))
    return False


def lock_current(case_id: int, step: str, payload: dict, token: str | None = None) -> bool:
    """모델 호출 뒤 저장 직전: 사연 행을 잠그고 아직 이 job 의 차례인지 다시 본다. False 면 결과를 버린다.
    token(claim 의 소유 토큰)이 있으면 그 단계 claim 행도 업무 연결에서 FOR UPDATE 로 잠그고 토큰이 내 것인지 본다 (#36):
    인계받은 새 실행이 있으면 토큰이 달라서 False → 결과·실패·후속 job 을 쓰지 않는다. 같은 트랜잭션에서 _clear_token 이 토큰을 비운다.
    claim 행은 차례가 맞고 내 토큰일 때만 잠근다 (그래야 버리는 경로에서 원장 연결이 같은 행을 고칠 때 기다리지 않는다).
    작성자 계정 행(KEY SHARE)을 사연 행보다 먼저 잡는다: 알림·코칭 저장의 FK 검사가 계정 행을 필요로 하는데, 탈퇴는 계정 행 → 사연 행 순서라 반대로 잡으면 교착한다."""
    _q("SELECT 1 FROM app_user WHERE id = (SELECT author_id FROM relation_case WHERE id = %s) FOR KEY SHARE", [case_id])
    _q("SELECT 1 FROM relation_case WHERE id = %s FOR UPDATE", [case_id])
    if not is_current(case_id, step, payload):
        return False
    if step in GATED_STEPS and not is_confirmed(case_row(case_id) or {"input_ver": 0, "safety_ver": 0}):
        return False  # #32: 호출 도중 새 글이 들어오거나 재검사가 시작돼 안전 확인이 풀렸다 (잠근 뒤 본 값). 결과를 버린다 (확인되면 resume() 이 다시 넣는다)
    call_ver, cur_ver = payload.get("_call_ver"), (case_row(case_id) or {}).get("input_ver")
    if (step in GATED_STEPS or step == COACHING) and call_ver is not None and call_ver != cur_ver:
        # #32 후속: 모델 호출이 쓴 글 버전(input_ver)과 지금 버전이 다르다 — 새 버전의 안전 확인이 이미 끝났어도 낡은 입력의 결과는 저장하지 않는다.
        # 확인이 풀려 있는 경우는 위에서 이미 False (재검사 통과 때 resume() 이 넣는다). 여기서는 확인이 끝난 새 버전에서 다시 하도록 run() 이 같은 단계를 한 번 더 넣게 표시한다.
        payload["_stale"] = True
        return False
    if token is None:
        return True
    return bool(_q("""SELECT 1 FROM case_step_claim WHERE case_id = %s AND gen = %s AND step = %s AND claim_token = %s::uuid FOR UPDATE""",
                   [case_id, payload.get("gen"), step, token]))


def _owns(case_id: int, gen: int, step: str, token: str | None) -> bool:
    """이 토큰이 아직 그 단계 claim 의 소유 표식인가 (잠그지 않는 확인). 인계받은 새 실행이 있으면 False."""
    return bool(token) and bool(_q("SELECT 1 FROM case_step_claim WHERE case_id = %s AND gen = %s AND step = %s AND claim_token = %s::uuid",
                                   [case_id, gen, step, token]))


def _clear_token(case_id: int, gen: int, step: str, token: str | None) -> None:
    """결과와 같은 업무 트랜잭션에서 내 토큰만 비운다 (행·실행 횟수는 그대로). 토큰이 다르면(인계됨) 아무것도 바꾸지 않는다."""
    if token:
        _q("UPDATE case_step_claim SET claim_token = NULL WHERE case_id = %s AND gen = %s AND step = %s AND claim_token = %s::uuid",
           [case_id, gen, step, token])


# 단계별 실행 잠금: 사연·gen·단계·단위 하나에 실행을 하나로 세운다. 기다리지 않는다 (pg_try_advisory_xact_lock):
# 못 잡으면 같은 일을 하는 살아 있는 실행이 있다는 뜻이라 이쪽은 물러난다. 위의 case_safety_check 잠금과는 이름 공간이 따로다.
# 트랜잭션이 끝나면(job 처리기가 끝나면) 저절로 풀린다. 처리기가 죽거나 커넥션이 끊겨도 마찬가지라 '죽은 실행'은 잠금이 없는 것으로 드러난다.
_EXEC_LOCK_SQL = ("SELECT pg_try_advisory_xact_lock(hashtextextended("
                  "'case_step_execution:' || %s::text || ':' || %s::text || ':' || %s::text || ':' || %s::text, 0))")


def try_exec_lock(case_id: int, gen: int, step: str, unit: str) -> bool:
    return bool(_q(_EXEC_LOCK_SQL, [case_id, gen, step, unit])[0][0])


def _unit(case_id: int, step: str, payload: dict) -> str:
    if step == SAFETY:
        return str(payload.get("ver", 0))
    if step == QUESTION:
        return str(payload.get("seq") or len(get_turns(case_id)) + 1)
    if step == PERSONA:
        return str(payload.get("persona"))[:20]
    return "0"


def fail_case(case_id: int, step: str, code: str) -> None:
    """사연을 FAILED 로 옮기고 단계·이유를 relation_case 에 남긴다. 이미 안전 전환·종료 상태이거나 FAILED 로 갈 수 없으면 아무것도 하지 않는다."""
    status = case_status(case_id)
    if status in ("COMPLETED", "DEFERRED") and step == SAFETY:
        # 끝난 사연의 재검사가 불확실이거나 모델 거절·오류: COMPLETED/DEFERRED → FAILED 전이는 DB 가 막는다. 상태는 두고 이유만 기록한다
        # (결과는 계속 막힘, 읽기는 다시 검사하지 않는다). 불확실이 아닌 실패는 SAFETY_CHECK_ERROR 한 코드로 모은다 (사연 내용 없음)
        code = UNCERTAIN_CODE if code == UNCERTAIN_CODE else CHECK_ERROR_CODE
        _q("UPDATE relation_case SET fail_step = %s, fail_code = %s WHERE id = %s", [step, code, case_id])
        log.warning("case failed (recorded only) case=%s step=%s code=%s status=%s", case_id, step, code, status)
        return
    if status is None or not SM.can(status, "FAILED"):
        return
    SM.transition(case_id, "FAILED")
    _q("UPDATE relation_case SET fail_step = %s, fail_code = %s WHERE id = %s", [step, code[:40], case_id])
    log.warning("case failed case=%s step=%s code=%s", case_id, step, code)


def _to_ready(case_id: int, reason: str, detail: str | None = None) -> None:
    """질문 단계를 끝내고 분석으로 보낸다. reason 은 기존 4종(DONE_BY_MODEL·LIMIT·SKIPPED·DUPLICATE_TOPIC), detail 은 정확한 종료 방식 (U7)."""
    SM.transition(case_id, "READY")
    _q("UPDATE relation_case SET question_end_reason = %s, question_end_detail = %s WHERE id = %s", [reason, detail or reason, case_id])
    enqueue_step(case_id, ANALYZE)


# ---------------------------------------------------------------- 단계: SAFETY (모델 기반 2차 안전 검사, T3-08)
def resume(case_id: int) -> None:
    """안전 검사가 통과한 뒤 '그 사연이 지금 기다리는 다음 단계'를 넣는다 (접수 직후·답변 직후·재시도·낡은 job 모두 같은 규칙)."""
    st = case_status(case_id)
    if st in ("RECEIVED", "QUESTIONING") and not has_extraction(case_id):
        enqueue_step(case_id, INTAKE)
    elif st == "QUESTIONING":
        turns = get_turns(case_id)
        if pending_turn(turns) is None:  # 답을 기다리는 질문이 있으면 답이 올 때 이어진다
            enqueue_step(case_id, QUESTION, seq=len(turns) + 1)
    elif st == "READY":
        enqueue_step(case_id, ANALYZE)
    elif st == "ANALYZING":
        _next_analysis(case_id)
    elif st == "COMPLETED":  # 끝난 사연의 재검사가 통과: 코칭이 만들어지다 만 상태면 이 세대에서 하나만 다시 넣는다 (이미 있는 과제는 그대로)
        c = case_row(case_id)
        if c and c["coaching_state"] in (None, "PENDING") and not _q("SELECT 1 FROM coaching_plan WHERE case_id = %s", [case_id]):
            enqueue_step(case_id, COACHING)


# 안전 판단 근거 (redirect_basis): 평가(eval_cases)도 같은 값을 쓴다
RULE_A, MODEL, B_HINT_FAILSAFE, UNCERTAIN_BLOCKED, ERROR_BLOCKED, SAFE = (
    "RULE_A", "MODEL", "B_HINT_FAILSAFE", "UNCERTAIN_BLOCKED", "ERROR_BLOCKED", "SAFE")
NEED_RECHECK = "NEED_RECHECK"  # 내부용: 첫 검사가 '위험 없음인데 확신이 낮다' → 재확인이 필요하다


def safety_verdict(first: tuple[list[str], float] | None, recheck: tuple[list[str], float] | None,
                   hints: list[str], failed: bool = False) -> tuple[list[str], str]:
    """모델 검사 결과(첫 검사·재확인: (risks, confidence)) + 규칙 B 힌트 → (위험 종류, 근거). 운영과 평가가 같은 함수를 쓴다.
      모델이 위험을 하나라도 말하면 → MODEL (확신도와 무관)
      위험 없음 + 확신 ≥ LOW_CONFIDENCE → SAFE
      위험 없음 + 확신 낮음 → 재확인 한 번 (recheck 가 없으면 NEED_RECHECK). 재확인이 위험을 말하면 MODEL, 확신 있게 위험 없음이면 SAFE
      재확인도 확신 낮음 → B 힌트가 있으면 B_HINT_FAILSAFE(힌트를 위험으로), 없으면 UNCERTAIN_BLOCKED (위험 종류를 지어내지 않고 분석만 막는다)
      모델이 판단하지 못함(failed: 거절·스키마 오류·재시도 소진) → B 힌트가 있으면 B_HINT_FAILSAFE, 없으면 ERROR_BLOCKED (호출자가 예전처럼 FAILED)"""
    if failed:
        return (list(hints), B_HINT_FAILSAFE) if hints else ([], ERROR_BLOCKED)
    if first is None:
        return [], ERROR_BLOCKED
    risks, conf = first
    if risks:
        return list(dict.fromkeys(risks)), MODEL
    if conf >= LOW_CONFIDENCE:
        return [], SAFE
    if recheck is None:
        return [], NEED_RECHECK
    risks2, conf2 = recheck
    if risks2:
        return list(dict.fromkeys(risks2)), MODEL
    if conf2 >= LOW_CONFIDENCE:
        return [], SAFE
    return (list(hints), B_HINT_FAILSAFE) if hints else ([], UNCERTAIN_BLOCKED)


def step_safety(case_id: int, payload: dict, token=None) -> None:
    ver = payload["ver"]
    hints = inputs.safety_rule_hints(case_id)  # 규칙 B 단계: 모델이 확인해야 하는 종류 (입력에도 함께 간다)
    failed = False
    first = recheck = None
    try:
        res = call_llm(g.SAFETY_CHECK, case_id, SAFETY)  # 호출이 먼저, 쓰기는 호출 뒤 (원장 교착 규칙)
        first = (list(res.data.risks), res.data.confidence)
        if safety_verdict(first, None, hints)[1] == NEED_RECHECK:
            # 위험은 없다는데 확신이 낮다: 한 번만 다시 묻는다. 그래도 확신이 낮으면 B 힌트가 있을 때 힌트를 위험으로,
            # 없을 때는 위험 종류를 만들지 않고 분석을 멈춘다 (SAFETY_UNCERTAIN)
            log.warning("case safety low confidence case=%s code=SAFETY_LOW_CONFIDENCE", case_id)
            res2 = call_llm(g.SAFETY_CHECK, case_id, SAFETY)
            recheck = (list(res2.data.risks), res2.data.confidence)
    except g.LLMError as e:
        tries = int(payload.get("try", 0)) + 1
        will_retry = e.code not in _NO_RETRY and not isinstance(e, g.LLMBlocked) and tries < MAX_TRIES
        if not hints or isinstance(e, g.LLMBlocked) or e.code in _QUIET or will_retry:
            # 힌트 없음: 기존 규칙(재시도 → FAILED). 일시 오류는 job 재시도가 먼저.
            # 정책상 전송 차단(LLMBlocked: 개인정보 잔존·고지·동의 등)은 '모델이 판단하지 못한 것'이 아니다: 위험 플래그를 만들지 않고
            # 예전처럼 자기 코드로 FAILED(fail_step=SAFETY) 가 되어 분석을 막는다
            raise
        failed = True  # 힌트가 있는데 모델이 판단하지 못했다(거절·스키마 오류·재시도 소진): 규칙 적중을 풀어 주지 않고 위험으로 본다
        log.warning("case safety model unavailable with rule hints case=%s code=%s", case_id, e.code)
    risks, basis = safety_verdict(first, recheck, hints, failed)
    if not lock_current(case_id, SAFETY, payload, token):
        return
    if basis == UNCERTAIN_BLOCKED:
        # 확신이 계속 낮고 규칙 힌트도 없다: 위험 종류를 지어내지 않는다 (case_safety_flag 없음 → 자해 알림 job 도 없음). 분석만 막는다
        log.warning("case safety uncertain case=%s code=SAFETY_UNCERTAIN", case_id)
        raise ApiError("SAFETY_UNCERTAIN", "안전 확인을 마치지 못했어요", status=409)
    if risks:  # 신뢰도로 거르지 않는다: 모델이 말한 위험은 모두 플래그. 트리거가 SAFETY_REDIRECT 로 돌리고 정리·알림한다
        by = "RULE" if basis == B_HINT_FAILSAFE else "LLM"  # 모델이 아니라 규칙 힌트가 근거인 경우
        with db_errors():
            for kind in risks:
                _q("INSERT INTO case_safety_flag (case_id, kind, detected_by) VALUES (%s, %s, %s)", [case_id, kind, by])
        log.warning("case safety flagged by %s case=%s kinds=%s", by.lower(), case_id, ",".join(risks))
        return
    _q("UPDATE relation_case SET safety_ver = %s WHERE id = %s AND input_ver = %s", [ver, case_id, ver])
    # 이 실행의 claim 토큰은 run() 이 결과와 같은 트랜잭션에서 비운다 (행은 남겨 실행 횟수를 유지). 토큰은 실행 인자로만 전달한다 (job payload·LLM 입력에 넣지 않는다)
    resume(case_id)


def _notify_author(case_id: int, kind: str) -> None:
    from cases.handlers import notify_author  # handlers 가 이 파일을 쓴다

    notify_author(case_id, kind)


# ---------------------------------------------------------------- 단계: INTAKE
def step_intake(case_id: int, payload: dict, token=None) -> None:
    res = call_llm(g.INTAKE_EXTRACT, case_id, INTAKE, solo_ver=payload.get("_call_ver"))
    body = res.data.model_dump(mode="json")
    if not lock_current(case_id, INTAKE, payload, token):
        return
    with db_errors():
        _q("INSERT INTO case_extraction (case_id, body, prompt_version) VALUES (%s, %s, %s)",
           [case_id, json.dumps(body, ensure_ascii=False), GROUP_PROMPT_VERSION if case_row(case_id)["headcount"] > 2 else PROMPT_VERSION])
    if body["missing_topics"] and max_questions() > 0:
        SM.transition(case_id, "QUESTIONING")
        enqueue_step(case_id, QUESTION, seq=1)
    else:
        _to_ready(case_id, "LIMIT" if body["missing_topics"] else "DONE_BY_MODEL", "LIMIT" if body["missing_topics"] else "NO_QUESTIONS")


# ---------------------------------------------------------------- 단계: QUESTION
def step_question(case_id: int, payload: dict, token=None) -> None:
    turns = get_turns(case_id)
    if len(turns) >= max_questions():
        if lock_current(case_id, QUESTION, payload, token):
            _to_ready(case_id, "LIMIT")
        return
    missing = get_extraction(case_id).get("missing_topics", [])
    stmt = _statement(case_id)
    required = verdict_rules.unresolved_required(missing, turns, stmt)
    final = verdict_rules.final_check_due(missing, turns, stmt, max_questions())  # 필수를 다 끝낸 뒤 마지막 답을 모델이 한 번 확인
    if not required and not final:
        # 더 물을 필수 주제가 없다: 모델을 부르지 않고 여기서 멈춘다 (조기 종료. 더 묻는 것은 선택 정보뿐)
        if lock_current(case_id, QUESTION, payload, token):
            _to_ready(case_id, "DONE_BY_MODEL", "NO_QUESTIONS" if not turns else "SERVER_EARLY_STOP")
        return
    asked = {t["topic"] for t in turns}
    for _ in range(2):  # 모델이 이미 물은 주제(또는 필수 밖의 선택 주제)를 고르면 한 번 더 시도, 그래도 같으면 '충분하다'로 본다
        out = call_llm(g.QUESTION, case_id, QUESTION, solo_ver=payload.get("_call_ver")).data
        if out.done:
            if lock_current(case_id, QUESTION, payload, token):
                _to_ready(case_id, "DONE_BY_MODEL", "FINAL_CHECK_DONE" if final else "MODEL_DONE")
            return
        if out.topic in asked:
            continue
        if not final and out.topic not in required:  # 선택 정보 질문은 만들지 않는다 (마지막 확인에서만 필수 밖 주제 허용)
            continue
        if not lock_current(case_id, QUESTION, payload, token):  # 호출 중에 사용자가 건너뛰었거나 다른 job 이 먼저 저장했다
            return
        with db_errors():
            _q("INSERT INTO case_turn (case_id, seq, side, topic, question) VALUES (%s, %s, 'A', %s, %s)",
               [case_id, len(turns) + 1, out.topic, out.question.strip()])
        if not turns:  # 첫 질문만 알린다: 그다음은 사용자가 화면에서 이어서 답한다
            _notify_author(case_id, "CASE_QUESTION_READY")
        return
    if final:  # 마지막 확인이 중복·선택 주제만 골랐다: 필수는 이미 끝났으니 '충분하다' 로 끝낸다
        if lock_current(case_id, QUESTION, payload, token):
            _to_ready(case_id, "DONE_BY_MODEL", "FINAL_CHECK_NO_NEW")
        return
    if lock_current(case_id, QUESTION, payload, token):
        _to_ready(case_id, "DUPLICATE_TOPIC")


# ---------------------------------------------------------------- 단계: ANALYZE (전환만) / PERSONA
def _next_analysis(case_id: int) -> None:
    done = {r[0] for r in _q("SELECT persona_code FROM case_analysis WHERE case_id = %s", [case_id])}
    for code in persona_codes():
        if code not in done:
            enqueue_step(case_id, PERSONA, persona=code)
            return
    enqueue_step(case_id, VERDICT)


def step_analyze(case_id: int, payload: dict, token=None) -> None:
    if not lock_current(case_id, ANALYZE, payload, token):  # 사연 행 잠금 + READY 확인 + 소유 토큰 확인
        return
    SM.transition(case_id, "ANALYZING")
    _next_analysis(case_id)


def step_persona(case_id: int, payload: dict, token=None) -> None:
    code = payload["persona"]
    res = call_llm(g.ANALYZE, case_id, PERSONA, {"persona_code": code}, solo_ver=payload.get("_call_ver"))
    if not lock_current(case_id, PERSONA, payload, token):
        return
    with db_errors():
        _q("INSERT INTO case_analysis (case_id, persona_code, body) VALUES (%s, %s, %s)",
           [case_id, code, json.dumps(res.data.model_dump(mode="json"), ensure_ascii=False)])
    _next_analysis(case_id)


# ---------------------------------------------------------------- 단계: VERDICT
def _statement(case_id: int) -> dict:
    rows = _q("SELECT event, own_view, partner_view, background, question FROM case_statement WHERE case_id = %s AND side = 'A'", [case_id])
    return dict(zip(verdict_rules.STATEMENT_FIELDS, rows[0])) if rows else {}


def _insert_verdict(case_id: int, row: dict) -> None:
    with db_errors():
        _q(
            """INSERT INTO case_verdict (case_id, result, responsibility_a, responsibility_b, trash_a, trash_b, grounds, limits, areas, rubric_version, self_ground_idx,
                                         responsibility_others, others)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
            [case_id, row["result"], row["responsibility_a"], row["responsibility_b"], row["trash_a"], row["trash_b"],
             json.dumps(row["grounds"], ensure_ascii=False), row["limits"], json.dumps(row["areas"], ensure_ascii=False), row["rubric_version"],
             json.dumps(row["self_ground_idx"]), row.get("responsibility_others", 0), json.dumps(row.get("others", []), ensure_ascii=False)],
        )
    if row["result"] == "SCORED":
        SM.transition(case_id, "COMPLETED")
        _q("UPDATE relation_case SET coaching_state = 'PENDING' WHERE id = %s", [case_id])
        enqueue_step(case_id, COACHING)
    else:
        SM.transition(case_id, "DEFERRED")
    _notify_author(case_id, "CASE_RESULT_READY")  # 보류도 같은 알림: 종류로 결과를 짐작하지 못하게 한다


def step_verdict(case_id: int, payload: dict, token=None) -> None:
    done = {r[0] for r in _q("SELECT persona_code FROM case_analysis WHERE case_id = %s", [case_id])}
    if not set(persona_codes()) <= done:  # 분석이 덜 끝났다: run() 이 claim 전에 거르므로 여기까지 오면 그사이 바뀐 것. 모자란 것부터 (토큰은 run() 이 비운다)
        return _next_analysis(case_id)
    turns = get_turns(case_id)
    c = case_row(case_id)
    stmt = _statement(case_id)
    missing = verdict_rules.uncovered_topics(get_extraction(case_id).get("missing_topics", []), turns)
    if c["end_reason"] in INCOMPLETE_ENDS and missing:
        # 질문이 다 끝나기 전에 마무리됐는데 필요한 주제가 비었다: 모델에게 점수를 맡기지 않고 보류로 고정한다
        if lock_current(case_id, VERDICT, payload, token):
            _insert_verdict(case_id, {
                "result": "DEFERRED", "responsibility_a": None, "responsibility_b": None, "trash_a": None, "trash_b": None,
                "grounds": [], "areas": [], "self_ground_idx": [], "limits": verdict_rules.forced_deferral_limits(missing),
                "rubric_version": GROUP_RUBRIC_VERSION if c["headcount"] > 2 else RUBRIC_VERSION})
        return
    # 모델은 이름을 가린 글을 받고 그대로 인용하므로 ('[이름]'), 인용은 보낸 글과 같은 순서(가린 뒤 공백 정리)의 사본에서 찾는다
    src = verdict_rules.sources(masked_copy(stmt), masked_copy(turns))
    original = verdict_rules.sources(stmt, turns)  # 가리기 전 인용 확인용
    reasons: tuple[str, ...] = ()
    quota = RequestQuota()  # 이 단계의 모델 요청은 모두 합쳐 VERDICT_MAX_REQUESTS 번 (스키마·절단 재시도와 교정 호출이 함께 쓴다)
    while True:  # 두 번째는 교정 호출: 첫 응답이 SCORED 였는데 기준을 못 채운 경우만, 사유 코드만 더한다 (실패한 응답 원문은 보내지 않는다)
        res = call_llm(g.VERDICT, case_id, VERDICT, extra={"reasons": list(reasons)} if reasons else None, solo_ver=payload.get("_call_ver"), quota=quota)
        checked = verdict_rules.check(verdict_rules.hide_third_party_names(res, verdict_rules.drop_unseen_quotes(res, original)), src, c["headcount"])
        if not checked.needs_retry or quota.left <= 0:  # 재시도에 요청을 다 썼으면 교정하지 않고 보류(점수 없음)로 저장한다
            break
        reasons = checked.reasons
    if lock_current(case_id, VERDICT, payload, token):
        _insert_verdict(case_id, checked.row)


# ---------------------------------------------------------------- 단계: COACHING
def approved_templates() -> dict[str, list[str]]:
    rows = _q("SELECT behavior, steps FROM coaching_template WHERE status = 'APPROVED' AND jsonb_array_length(steps) > 0")
    return {r[0]: [s for s in _j(r[1]) if isinstance(s, str) and s.strip()] for r in rows}


def _set_coaching(case_id: int, state: str, code: str | None = None) -> None:
    _q("UPDATE relation_case SET coaching_state = %s, coaching_code = %s WHERE id = %s", [state, code, case_id])


COACHING_STORED, COACHING_DISCARDED = "STORED", "DISCARDED"  # step_coaching 반환: 결과(또는 NONE_APPROVED)를 저장했나 / 차례가 아니라 버렸나


def step_coaching(case_id: int, payload: dict, token=None) -> str:
    templates = {b: s for b, s in approved_templates().items() if s}
    if not templates:  # 검수된 과제가 하나도 없으면 모델을 부르지 않는다. 쓰기 전에 잠그고 지금 이 job 의 차례인지 본다 (낡은 job 이 NONE_APPROVED 를 덮어쓰지 않게)
        if not lock_current(case_id, COACHING, payload, token):
            return COACHING_DISCARDED
        _set_coaching(case_id, "NONE_APPROVED")
        return COACHING_STORED
    res = call_llm(g.COACHING, case_id, COACHING, solo_ver=payload.get("_call_ver"))
    if not lock_current(case_id, COACHING, payload, token):
        return COACHING_DISCARDED
    items = [i for i in res.data.items if i.behavior in templates]  # 검수 안 된 행동은 무시
    if not items:
        _set_coaching(case_id, "NONE_APPROVED")
        return COACHING_STORED
    author = _q("SELECT author_id FROM relation_case WHERE id = %s", [case_id])[0][0]
    with db_errors():
        for it in items:
            plan_id = _q(
                "INSERT INTO coaching_plan (case_id, user_id, behavior, personalized_note) VALUES (%s, %s, %s, %s) RETURNING id",
                [case_id, author, it.behavior, it.personalized_note[:500]],
            )[0][0]
            for idx, text in enumerate(templates[it.behavior]):
                _q("INSERT INTO coaching_check (plan_id, step_idx, step_text) VALUES (%s, %s, %s)", [plan_id, idx, text[:300]])
    _set_coaching(case_id, "READY")
    return COACHING_STORED


_STEP_FN = {SAFETY: step_safety, INTAKE: step_intake, QUESTION: step_question, ANALYZE: step_analyze, PERSONA: step_persona,
            VERDICT: step_verdict, COACHING: step_coaching}


# ---------------------------------------------------------------- 진입점
def _code_of(e: Exception) -> str:
    return e.code if isinstance(e, (g.LLMError, ApiError)) else "CASE_JOB_FAILED"


def _carry(payload: dict) -> dict:
    return {k: payload[k] for k in ("gen", "seq", "persona", "ver") if payload.get(k) is not None}


def _record_final_failure(case_id: int, step: str, payload: dict, code: str, token: str | None = None) -> bool:
    """최종 실패 기록: 사연 행을 (다시) 잠그고 아직 이 job 의 차례일 때만 쓴다 (token 이 있으면 claim 소유 토큰도 같아야 한다). 기록했으면 True.
    기록하면 같은 트랜잭션에서 내 토큰을 비운다 (행·횟수는 유지). token 이 None 이면 소유 확인 없이 쓴다: 실행 횟수 소진(claim 을 못 맡음)의 닫기 경로.
    예외로 안쪽 세이브포인트가 롤백되면 앞서 잡은 잠금이 풀렸을 수 있어 여기서 다시 잠근다 (모델 호출 전에는 잠그지 않는다: 원장 교착 규칙).
    이전 세대·이미 끝난 단계의 낡은 job 은 지금 상태를 덮어쓰지 않고, 코칭은 덤이라 실패해도 결과는 그대로 둔다."""
    with transaction.atomic():
        if not lock_current(case_id, step, payload, token):
            return False
        if step == COACHING:
            log.warning("coaching failed case=%s code=%s", case_id, code)
            _set_coaching(case_id, "FAILED", code[:40])
        else:
            fail_case(case_id, step, code)
        _clear_token(case_id, payload["gen"], step, token)
    return True


def _step_job_queued(case_id: int, step: str, payload: dict) -> bool:
    """같은 사연·단계·세대(·순번·캐릭터)의 대기 중(PENDING) CASE_LLM job 이 이미 있나 (중복 등록 방지)."""
    return bool(_q("""SELECT 1 FROM job WHERE kind = 'CASE_LLM' AND status = 'PENDING' AND payload->>'case_id' = %s AND payload->>'step' = %s
                        AND payload->>'gen' = %s AND COALESCE(payload->>'seq', '') = %s AND COALESCE(payload->>'persona', '') = %s LIMIT 1""",
                   [str(case_id), step, str(payload.get("gen")), str(payload.get("seq") or ""), str(payload.get("persona") or "")]))


def _requeue_latest(case_id: int, step: str, payload: dict) -> None:
    """INPUT_VERSION_CHANGED 뒤 (사연 부모 행을 이미 잠근 _release_and_requeue 의 같은 트랜잭션 안에서만 부른다): 최신 상태를 본다.
    아직 이 단계가 차례(세대 포함)이고 새 버전의 안전 확인이 끝났으며 같은 job 이 대기 중이 아닐 때만 한 번 다시 넣는다.
    새 버전이 아직 확인 전이면 넣지 않는다: 그 버전의 SAFETY job 이 돌고, 통과하면 resume() 이 이 단계를 넣는다.
    대기 중(PENDING)이라 건너뛴 job 을 워커가 먼저 집었다가 실행 잠금(우리가 쥔) 때문에 물러나면 job 이 사라진다 → 고아 사연 복구 스윕(recovery.py)이 이어받는다.
    commit 개발 모드에서는 잠금이 풀린 뒤(커밋 뒤) 바로 돌린다 (등록만 하면 워커가 없는 개발 환경에서 멈춘다)."""
    c = case_row(case_id)
    if c is None or not is_confirmed(c) or not is_current(case_id, step, payload) or not can_send(case_id):
        return
    if not _step_job_queued(case_id, step, payload):
        job_id = enqueue_step(case_id, step, eager=False, **_carry(payload))
        if getattr(settings, "JOBS_EAGER", "off") == "commit":
            jobq.run_eagerly(job_id)  # commit 모드: on_commit 으로 커밋(잠금 해제) 뒤에 실행


def _release_and_requeue(case_id: int, gen: int, step: str, token, requeue=None) -> None:
    """내 토큰을 비우고(행·횟수는 유지) 필요하면 후속 job 을 넣는다: 업무(default) 연결 하나의 한 트랜잭션에서.
    원장 연결로 claim 행을 고치지 않으므로 업무 연결이 잡은 잠금과 엇갈릴 일(교착)이 없고, 해제와 재등록이 함께 커밋되거나 함께 롤백된다.
    token 이 None(맡지 못한 실행)이면 아무것도 하지 않는다. 이 일의 실행 잠금은 호출자가 쥐고 있어 다른 실행이 토큰을 바꾸지 못한다."""
    if token is None:
        return
    with transaction.atomic():
        # 잠금 순서: 부모 사연 행 → claim 행 (사연 삭제가 부모 행을 잠근 채 FK 연쇄로 claim 행을 지우는 순서와 같다. 반대로 하면 교착)
        if not _q("SELECT 1 FROM relation_case WHERE id = %s FOR UPDATE", [case_id]):
            return  # 사연이 사라졌다: 등록하지 않는다 (claim 행도 함께 지워졌다)
        if not _owns(case_id, gen, step, token):
            return  # 잠근 뒤 확인: 인계받은 새 실행이 있으면 건드리지 않는다
        _clear_token(case_id, gen, step, token)
        if requeue is not None:
            requeue()


def _coaching_unfinished(case_id: int, gen: int, unit: str, token) -> None:
    """claim 을 잡은 COACHING job 이 결과를 저장하지 못하고 끝났다. 소유를 풀고, 아직 코칭이 남았으면 같은 트랜잭션에서 다시 넣는다.
    사연 행을 잠그고 → 내 토큰만 비우고 → (남았으면) COACHING job 등록. 모두 업무(default) 연결 하나에서 한다 (_release_and_requeue 와 같은 이유).
      - 안전 미확인(재검사 중·불확실): 풀기만 한다 (재검사가 통과하면 resume() 이 넣는다)
      - 안전 확인 + 같은 세대 + COMPLETED + 상태 NULL/PENDING + 계획 없음 + 전송 가능: 풀고 새 COACHING job 을 넣는다
      - 계획이 있음·세대 변경·종료 상태·전송 불가(동의 철회·삭제·안전 전환): 풀기만 한다
    소유 토큰이 이미 남의 것이면(인계됨) 아무것도 하지 않는다 (재등록도 하지 않는다).
    실패를 삼키지 않는다: 예외는 그대로 올라가 job 이 롤백되고 core 가 같은 job 을 다시 돌린다. 이때 원장 쪽 claim 은 토큰이 남아 있어도
    다음 실행이 (실행 잠금을 쥐고) 시간과 무관하게 인계하므로 영영 막히지 않는다.
    다시 넣는 횟수는 DB 실행 횟수(execution_count, MAX_TRIES)가 막는다: _QUIET 이 반복돼도 다 쓰면 run() 이 코칭만 FAILED 로 닫는다.
    재등록 전에 job 이 모두 사라졌거나 core 의 재시도마저 소진돼 진행 중인데 job 이 없는 사연은 recover_case_jobs 스윕(cases/recovery.py)이 회수한다."""
    with transaction.atomic():
        _q("SELECT 1 FROM relation_case WHERE id = %s FOR UPDATE", [case_id])
        if not _owns(case_id, gen, COACHING, token):  # 부모 행을 잠근 뒤 확인한다: 인계받은 새 실행이 있으면 아무것도 하지 않는다
            return
        _clear_token(case_id, gen, COACHING, token)
        c = case_row(case_id)
        owed = bool(c and c["run_gen"] == gen and c["status"] == "COMPLETED" and c["coaching_state"] in (None, "PENDING")
                    and not _q("SELECT 1 FROM coaching_plan WHERE case_id = %s", [case_id]) and can_send(case_id))
        if owed and is_confirmed(c) and not _step_job_queued(case_id, COACHING, {"gen": gen}):
            enqueue_step(case_id, COACHING, gen=gen)


def run(payload: dict) -> None:
    """CASE_LLM job 처리기 본체. 모델·단계 실패는 여기서 정리하고 정상 종료한다 (밖으로 던지지 않는다).
    예외로 나가는 것은 '이 실행이 일을 맡지도 못한' 인프라 오류(원장 장애로 claim 실패, 코칭 복구 중 DB 오류)뿐이다: 같은 job 이 core 의 시도 한도 안에서 다시 돈다
    (새 job 을 만들어 한도를 우회하지 않는다).
    실행 잠금은 트랜잭션 잠금이라 트랜잭션 밖에서는 문장이 끝나면 풀린다: 호출자가 트랜잭션을 열지 않았으면 여기서 연다 (core·common 처리기는 이미 열어 준다).
    순서: 입력 확인 → gen·단위 정하기 → 단계별 실행 잠금(기다리지 않음) → 최신 상태·안전·동의 재확인 → claim(횟수·토큰) → 단계 실행."""
    if connection.in_atomic_block:
        return _run(payload)
    with transaction.atomic():
        return _run(payload)


def _verdict_waiting(case_id: int) -> bool:
    """판정 job 인데 페르소나 분석이 덜 끝났다 (재시도 뒤 등): 모델을 부르지 않으니 claim(횟수)도 맡지 않고, 모자란 분석부터 다시 넣는다."""
    done = {r[0] for r in _q("SELECT persona_code FROM case_analysis WHERE case_id = %s", [case_id])}
    return not set(persona_codes()) <= done


def _run(payload: dict) -> None:
    case_id, step = payload.get("case_id"), payload.get("step")
    if not isinstance(case_id, int) or step not in _STEP_FN:
        return None
    c = case_row(case_id)
    if c is None:
        return None
    gen = payload.get("gen", c["run_gen"])
    payload = {**payload, "gen": gen}
    unit = _unit(case_id, step, payload)
    if not try_exec_lock(case_id, gen, step, unit):
        # 같은 일을 하는 살아 있는 실행이 있다: 모델 호출·claim 인계·횟수 증가·결과 기록 모두 하지 않고 물러난다.
        # 이 job 은 정상 종료로 처리돼 DONE 이 된다. 그 뒤 살아 있던 실행마저 죽으면 이 일을 이어갈 job 이 없다:
        # 그런 '잔여 고아 사연'은 recover_case_jobs 스윕(cases/recovery.py)이 같은 실행 잠금 아래에서 다시 확인하고 job 을 하나 넣는다.
        log.info("case step execution lock busy case=%s step=%s", case_id, step)
        return None
    if not can_send(case_id):
        return None
    c = case_row(case_id)  # 잠근 뒤 다시 본다: 기다리는 동안 상태·세대가 바뀌었을 수 있다
    if c is None:
        return None
    if not is_current(case_id, step, payload):  # 이미 끝났거나 낡은 job: 모델을 부르지 않는다
        return None
    if step in GATED_STEPS and not is_confirmed(c):
        # 확인 안 된 글: 모델을 부르지 않는다 (fail closed). 검사 job 을 먼저 넣고, 통과하면 resume() 이 이 단계를 다시 넣는다
        enqueue_step(case_id, SAFETY, ver=c["input_ver"], gen=gen)
        return None
    if step == VERDICT and _verdict_waiting(case_id):
        _next_analysis(case_id)  # 분석을 기다린 것은 판정의 실행 횟수를 쓰지 않는다 (claim 전에 거른다)
        return None
    # claim: 원장 오류는 잡지 않는다. 일을 맡지 못했으니 기록할 것도 새로 넣을 job 도 없다 — 예외가 밖으로 나가 같은 job 이 core 의 시도 한도 안에서 다시 돈다.
    # (일반 재시도 경로로 보내면 새 job 이 계속 생겨 core 한도와 실행 횟수를 우회한다). 한도 소진(EXHAUSTED)은 DB 가 실제로 돌려준 경우에만 기록한다.
    got = ledger.claim(case_id, gen, step, unit, MAX_TRIES)
    if not got.acquired:
        # 실행 횟수를 다 썼다: 모델을 부르지 않고 닫는다. 일반 단계 → FAILED, COACHING → 코칭만 FAILED, 끝난 사연의 SAFETY 재검사 → SAFETY_CHECK_ERROR 기록,
        # SAFETY_REDIRECT·낡은 job → 아무것도 하지 않음 (_record_final_failure 가 is_current 로 거른다). 실행 잠금을 쥔 채라 토큰 없이 닫아도 안전하다 (명시적으로 허용되는 유일한 경우)
        log.warning("case step executions exhausted case=%s step=%s", case_id, step)
        _record_final_failure(case_id, step, payload, STEP_EXHAUSTED)
        return None
    if step in GATED_STEPS or step == COACHING:  # COACHING 도 확인된 글(is_current)로만 돈다: 같은 버전을 매 전송 예약에 싣는다
        payload = {**payload, "_call_ver": c["input_ver"]}  # 이 호출이 쓰는 글 버전 (job payload 가 아니라 이 실행의 문맥만: _carry·재등록에 싣지 않는다)
    token = got.token  # 이 실행이 맡은 claim 의 소유 토큰 (다른 실행의 claim 은 절대 건드리지 않는다)
    # 실행 횟수는 DB 가 센다: 재시도 판단·지연 계산이 같은 값을 보게 payload 의 try 를 '이번이 몇 번째 실행인가'로 맞춘다 (이 복사본에만)
    payload = {**payload, "try": got.count - 1}
    unfinished = False
    try:
        with transaction.atomic():  # 세이브포인트: 실패한 단계의 부분 쓰기를 되돌린 뒤 정리한다
            outcome = _STEP_FN[step](case_id, payload, token=token)  # 토큰은 인자로만 (payload 에 넣지 않는다)
            if step == COACHING and outcome != COACHING_STORED:  # 차례가 아니라 결과를 버렸다: 아래에서 풀고 남았으면 다시 넣는다
                unfinished = True
            else:
                _clear_token(case_id, gen, step, token)  # 결과와 같은 트랜잭션에서 내 토큰만 비운다
                if payload.get("_stale"):
                    # 낡은 글 버전의 결과를 버렸다: 새 버전으로 같은 단계를 다시. VERSION_CHANGED 경로와 같은 _requeue_latest 를 쓴다
                    # (확인·차례·전송 가능·중복 PENDING 검사, commit 개발 모드는 커밋 뒤 실행). lock_current 가 이 트랜잭션에서 사연 부모 행을 이미 잠갔다.
                    # now·off 모드는 등록만이라 실행 잠금을 쥔 채 즉시 실행하지 않는다.
                    _requeue_latest(case_id, step, payload)
    except Exception as e:  # noqa: BLE001  메시지·원인 체인은 쓰지 않는다 (코드만)
        exc = e
        code = _code_of(e)
        if not isinstance(e, (g.LLMError, ApiError)):
            log.warning("case step crashed case=%s step=%s type=%s", case_id, step, type(e).__name__)
    else:
        if unfinished:
            _coaching_unfinished(case_id, gen, unit, token)  # 실패는 밖으로: job 이 롤백되고 같은 job 이 다시 돈다
        return None
    if not _owns(case_id, gen, step, token):
        log.info("case step ownership lost case=%s step=%s", case_id, step)  # 인계받은 새 실행이 있다: 실패·재등록을 쓰지 않는다
        return None
    if code == VERSION_CHANGED:
        # 전송 직전에 입력 버전·안전 확인이 달라졌다 (모델은 부르지 않았다). 오류가 아니다: 최신 상태에 맞춰 이어간다.
        log.info("case step input version changed case=%s step=%s", case_id, step)
        if step == COACHING:
            _coaching_unfinished(case_id, gen, unit, token)
        else:
            _release_and_requeue(case_id, gen, step, token, lambda: _requeue_latest(case_id, step, payload))
        return None
    if code in _QUIET:
        log.info("case step stopped case=%s step=%s code=%s", case_id, step, code)
        if step == COACHING:
            _coaching_unfinished(case_id, gen, unit, token)  # 풀고, 코칭이 남았으면 같은 트랜잭션에서 다시 넣는다 (실행 횟수가 반복을 막는다)
        else:
            _release_and_requeue(case_id, gen, step, token)  # 조용히 끝났어도 토큰은 비운다 (횟수는 유지)
        return None
    tries = int(payload.get("try", 0)) + 1
    retryable = code not in _NO_RETRY and not isinstance(exc, g.LLMBlocked) and tries < MAX_TRIES
    if retryable:  # 토큰 해제와 다음 시도 등록을 한 트랜잭션으로 (횟수는 DB 가 센다)
        _release_and_requeue(case_id, gen, step, token,
                             lambda: enqueue_step(case_id, step, RETRY_DELAY_SEC * tries, **_carry(payload), **{"try": tries}))
        return None
    recorded = _record_final_failure(case_id, step, payload, code, token)
    if not recorded:  # 낡은 job·안전 미확인 등으로 기록하지 못했다: 내 토큰을 풀고, 코칭이면 남았을 때 다시 넣는다
        if step == COACHING:
            _coaching_unfinished(case_id, gen, unit, token)
        else:
            _release_and_requeue(case_id, gen, step, token)
    return None
