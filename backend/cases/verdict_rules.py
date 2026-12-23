"""판정 근거 검증 (T3-07, 서버 쪽 규칙). 순수 함수 — DB·LLM 없음. 판정 기준 r2 (2026-12-22).

근거(ground) 참조 형식: `S:<칸>` (event|own_view|partner_view|background) 또는 `T:<seq>` (추가 질문 답).
  - `S:question`(글쓴이가 AI 에게 한 질문)은 사실 근거가 아니라 ref 로 못 쓴다.
  - 확인된 진술(STATED) 근거는 ① 유효한 ref(비어 있지 않은 칸, '모름'이 아닌 답) ② 그 글의 부분 문자열인 quote(공백 정리 후 8~79자)를
    모두 갖춰야 인정한다. 하나라도 틀린 STATED 가 있으면 SCORED 를 인정하지 않는다.
  - SCORED 는 ① 서로 다른 유효 STATED 가 2개 이상 (같은 원문 구간의 겹치는 인용은 1개, 같은 칸의 다른 구절은 따로) ② 판단 가능 영역 2개 이상
    (ACTUAL_BEHAVIOR + 다른 한 영역, 서로 다른 근거에 연결; EMOTIONAL_IMPACT·SAFETY_SIGNAL 은 세지 않는다) ③ 영역·당사자별 근거는 유효한 STATED 번호만
    ④ A·B 모두 역할을 설명하는 유효 인용이 있어야 한다. 하나라도 못 채우면 교정 호출 1번(사유 코드만) 뒤에도 같으면 DEFERRED (숫자 4개 모두 null).
  - 숫자는 서버가 계산한다: 책임 비율은 기여 단계 두 개에서 (responsibility_split), 본인 행동 점수는 기본 단계 + 반복 가산 (self_behavior_score).
  - self_ground_idx: SCORED 일 때 A(작성자)의 행동 근거 번호만 (작성자 결과의 '내 행동 돌아보기'). B 의 행동 근거는 저장하지 않는다.
  - 안전 단서 영역(SAFETY_SIGNAL)이 표시되면 점수를 매기지 않고 DEFERRED (안전 절차에 맡긴다).
  - 3명 이상 사연(rubric r2-g1): 책임 비율은 등장인물 전체를 합쳐 100 (people_split). 위 SCORED 요건은 두 사람 사연과 같다. 제3자만 쓰는 틀린 인용은 빼고 검사한다.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from fractions import Fraction

from cases.llm import residual
from cases.llm.prompts import group_labels
from cases.llm.schemas import AREAS, GROUP_RUBRIC_VERSION, QUOTE_MAX, QUOTE_MIN, RUBRIC_VERSION, VerdictOut

REF_RE = re.compile(r"^(?:S:(?:event|own_view|partner_view|background)|T:[1-7])$")
STATEMENT_FIELDS = ("event", "own_view", "partner_view", "background", "question")
FACT_FIELDS = ("event", "own_view", "partner_view", "background")  # question 은 사실 근거가 아니다
INSUFFICIENT = "근거로 댈 수 있는 확인된 진술이 부족해 점수를 매기지 않았어요. "
TOPIC_LABELS = {
    "PRIOR_AGREEMENT": "사전 합의", "ACTUAL_BEHAVIOR": "실제 행동", "REPETITION": "반복 여부", "PARTNER_EXPLANATION": "상대의 설명",
    "CONTEXT": "전후 맥락", "FACT_VS_INTERPRETATION": "사실과 해석", "RISK": "위험 신호",
}


def norm(s: str | None) -> str:
    return " ".join((s or "").split())


def sources(statement: dict, turns: list[dict]) -> dict[str, str]:
    """ref → 공백 정리한 (마스킹된) 원문. 비어 있는 칸·'모름' 답·question 칸은 들어가지 않는다."""
    out = {f"S:{f}": norm(statement.get(f)) for f in FACT_FIELDS if norm(statement.get(f))}
    out.update({f"T:{t['seq']}": norm(t["answer"]) for t in turns if norm(t.get("answer")) and not t.get("answer_unknown")})
    return out


def closed_topics(turns: list[dict]) -> set[str]:
    """다시 묻지 않을 주제: 이미 물었고 구체적 답을 받았거나 '모름'·건너뛰기로 닫힌 것.
    건너뛰기(flow.skip_questions)는 대기 중 질문을 answer_unknown=TRUE 로 닫으므로 저장된 모양이 '모름' 과 같다 (answer 가 비어 있음).
    둘 다 '다시 묻지 않음 + 확보 못 함' 으로 똑같이 다루므로 구별할 필요가 없다."""
    return {t["topic"] for t in turns if norm(t.get("answer")) or t.get("answer_unknown")}


def secured_topics(turns: list[dict]) -> set[str]:
    """실제로 확보된 주제: 그 주제 질문에 구체적인 답(비어 있지 않고 '모름'·건너뛰기 아님)을 받은 것만. 다른 주제의 답은 해당하지 않는다."""
    return {t["topic"] for t in turns if norm(t.get("answer")) and not t.get("answer_unknown")}


def unresolved_required(missing_topics: list[str], turns: list[dict], statement: dict | None = None) -> list[str]:
    """더 물을 필수 주제 (추출 순서 = 중요한 순): 아직 닫히지 않은 것(답을 받았거나 '모름'·건너뛰기로 닫힌 주제는 뺀다). 질문 입력·조기 종료가 쓴다. 판정 보류 근거가 아니다.
    진술에 '약속했다'·'매번' 같은 표현이 있다는 이유만으로 주제를 빼지 않는다 (표현이 있어도 합의 내용·적용 범위·예외처럼 판단에 필요한 조건이 빠져 있을 수 있다).
    이미 진술에 구체적으로 있는 사실은 INTAKE 가 필수 주제로 애초에 적지 않는다. statement 인자는 호출부 호환용이며 쓰지 않는다."""
    skip = closed_topics(turns)
    return [t for t in dict.fromkeys(missing_topics) if t not in skip]


def final_check_due(missing_topics: list[str], turns: list[dict], statement: dict, max_questions: int) -> bool:
    """필수 주제를 모두 끝냈을 때, 모델이 마지막 답을 한 번도 못 봤으면 QUESTION 을 딱 한 번 더 부른다 (새로 드러난 핵심 사실 확인).
    결정적 조건: 필수 남음 없음 · 질문 여유 있음 · 마지막 답이 구체적 답(모름·건너뛰기 아님) · 모든 질문이 필수 주제였음
    (필수 밖 주제 질문이 이미 있으면 그것이 이 확인의 결과이므로 다시 하지 않는다)."""
    if not turns or len(turns) >= max_questions or unresolved_required(missing_topics, turns, statement):
        return False
    last = turns[-1]
    if not norm(last.get("answer")) or last.get("answer_unknown"):
        return False
    return all(t["topic"] in missing_topics for t in turns)


def uncovered_topics(missing_topics: list[str], turns: list[dict]) -> list[str]:
    """강제 보류의 근거: 필수 주제 중 확보되지 않은 것. 구체적인 답이 있어야만 확보로 센다 (모름·건너뛰기·다른 주제의 답·진술 키워드는 아님).
    필수 주제는 애초에 '진술에 구체적으로 없는 것' 으로 추출되므로 진술 칸 길이·키워드로 보류를 풀지 않는다."""
    got = secured_topics(turns)
    return [t for t in dict.fromkeys(missing_topics) if t not in got]


def forced_deferral_limits(topics: list[str]) -> str:
    names = ", ".join(TOPIC_LABELS.get(t, t) for t in topics)
    return f"추가 질문이 다 끝나기 전에 마무리돼 아직 확인하지 못한 내용({names})이 있어요. 점수는 매기지 않고 판단을 보류해요. 참고용 의견이며 법적 판단이 아니에요."


# ---------------------------------------------------------------- SCORED 인정 임계값 (r1, 2026-12-22 Astra high 결정)
MIN_DISTINCT_STATED = 2  # 서로 다른 유효 STATED 근거 (같은 원문 구간의 겹치는 인용은 1개)
MIN_AREAS = 2  # 판단 가능 영역: ACTUAL_BEHAVIOR + 아래 중 하나, 서로 다른 근거
CORE_AREA = "ACTUAL_BEHAVIOR"
PARTNER_AREAS = ("PRIOR_AGREEMENT", "REPETITION", "PARTNER_RESPONSE", "CONTEXT", "COMMUNICATION", "ACCOUNTABILITY")  # EMOTIONAL_IMPACT·SAFETY_SIGNAL 은 최소 요건에 안 센다
RESPONSIBILITY_STEP, RESPONSIBILITY_CAP = 5, 90
REPEAT_BONUS, REPEAT_BONUS_BASES = 10, (20, 40, 65)  # 기본점 90 에는 반복이 이미 반영돼 있어 가산하지 않는다
SAFETY_DEFERRED = "글에서 안전과 관련해 확인이 필요한 단서가 보여 점수는 매기지 않고, 안전 안내 절차를 우선해요. "
# 교정 호출에 더하는 사유 코드 (실패한 응답 원문은 보내지 않는다)
REASONS = ("BAD_QUOTE", "FEW_GROUNDS", "FEW_AREAS", "AREA_LINK", "AREAS_INCOMPLETE", "PARTY_GROUNDS", "BEHAVIOR_GROUNDS")


@dataclass
class Checked:
    row: dict  # case_verdict 에 넣을 값 (result, responsibility_a.., grounds, limits, areas, rubric_version, self_ground_idx)
    needs_retry: bool
    downgraded: bool  # SCORED 였으나 근거 부족·불일치로 DEFERRED 가 됨
    reasons: tuple[str, ...] = ()  # 교정 호출에 더할 사유 코드


def responsibility_split(level_a: int, level_b: int) -> tuple[int, int] | None:
    """기여 단계 두 개 → (책임 A, 책임 B). r2: 높은 쪽 100*(높은 단계+1)/(a+b+2) 를 가장 가까운 5 로 (정확히 중간이면 50 쪽), 높은 쪽 최대 90
    (단계 0~4 에서 실제 최대는 85). 둘 다 0 이면 None(보류)."""
    total = level_a + level_b
    if total <= 0:
        return None
    hi = max(level_a, level_b)
    x = Fraction(100 * (hi + 1), total + 2) / RESPONSIBILITY_STEP
    fl = x.__floor__()
    rem = x - fl
    units = fl + 1 if rem > Fraction(1, 2) else fl  # 높은 쪽 비율은 항상 50 이상이라 '중간'이면 내림 = 50 에 가까운 쪽
    share = min(units * RESPONSIBILITY_STEP, RESPONSIBILITY_CAP)
    return (share, 100 - share) if level_a >= level_b else (100 - share, share)


# ---------------------------------------------------------------- 3명 이상 (r2-g1)
# A·B 의 기여 단계 a, b 와 제3자 중 가장 높은 단계 t 하나로 제3자 '합'을 정한다 (제3자가 여럿이라고 단계를 더하지 않는다).
#   t 가 없거나 0: responsibility_split 그대로 (전원 0 이면 보류).
#   w = t + (a = b = 0 이면 1),  제3자 합 = 100*w/(a+b+2+w) 를 10 단위로 (정확히 중간이면 내림),  R = 100 - 제3자 합
#   A·B 중 높은 쪽 = R*(높은 단계+1)/(a+b+2) 를 5 단위로 (중간이면 내림), 낮은 쪽 = R - 높은 쪽. 같은 단계면 R/2 씩 (R 은 10 의 배수).
#   제3자 개인 = 제3자 합을 기여 단계에 비례해 1% 단위 최대 나머지로 (나머지가 같으면 이름표 순). '최소 5%' 는 없다.
THIRD_TOTAL_STEP = 10


def _round_half_down(x: Fraction, step: int) -> int:
    units = x / step
    fl = units.__floor__()
    return (fl + 1 if units - fl > Fraction(1, 2) else fl) * step


def _proportional(total: int, levels: list[int]) -> list[int]:
    """total 을 levels 에 비례해 1 단위로 (최대 나머지, 같으면 앞쪽). levels 의 합은 0 보다 크다."""
    quotas = [Fraction(total * x, sum(levels)) for x in levels]
    got = [q.__floor__() for q in quotas]
    for i in sorted(range(len(levels)), key=lambda k: (got[k] - quotas[k], k))[:total - sum(got)]:
        got[i] += 1
    return got


def people_split(level_a: int, level_b: int, others: list[int]) -> tuple[int, int, list[int]] | None:
    """기여 단계(0~4) → (A 몫, B 몫, 제3자 몫 목록(others 와 같은 순서 = 이름표 순)). 모두 0 이면 None(보류)."""
    top = max(others, default=0)
    if top == 0:
        two = responsibility_split(level_a, level_b)
        return None if two is None else (two[0], two[1], [0] * len(others))
    weight = top + (1 if level_a == level_b == 0 else 0)
    third = _round_half_down(Fraction(100 * weight, level_a + level_b + 2 + weight), THIRD_TOTAL_STEP)
    rest = 100 - third
    high = _round_half_down(Fraction(rest * (max(level_a, level_b) + 1), level_a + level_b + 2), RESPONSIBILITY_STEP)
    a, b = (high, rest - high) if level_a >= level_b else (rest - high, high)
    return a, b, _proportional(third, others)


NO_STATED_ROLE = "글에서 뒷받침하는 진술을 확인하지 못해 몫을 두지 않았어요."
NEUTRAL_WHO, NEUTRAL_ROLE = "다른 사람", "글에 나온 말과 행동만 보고 정리했어요."
HIDDEN_NAME = "[이름]"
# 낙인 표현 (짧게). '쓰레기' 는 집안일 다툼의 낱말이기도 해서 역할 문장에서는 사람을 가리키는 꼴만 본다 (who 는 관계만 적는 칸이라 어떤 꼴이든)
_STIGMA = re.compile(r"상간[녀남]|불륜[녀남]|꼬드[기긴겨겼길김]|나쁜\s*(?:놈|년|사람)|쓰레기\s*(?:같|놈|년|인간|새끼|처럼|취급)|인간\s*쓰레기|양아치")
_SCHOOL_OR_AGE = re.compile(r"[가-힣A-Za-z]{2,}(?:초등학교|중학교|고등학교|대학교|대학원)|\d{1,3}\s*(?:살|세(?![가-힣])|학년)")


def _unfit(text: str) -> bool:
    """제3자 문구에 낙인 표현이나 식별 정보(가림 자리표시자·가명 표기·잔존 신호·학교·반·기수·캠퍼스·나이)가 있나."""
    from cases.public import deidentify  # 공개 요약과 같은 비식별 규칙 (public 이 이 모듈의 사용자를 import 하므로 여기서)

    return (bool(_STIGMA.search(text) or _SCHOOL_OR_AGE.search(text) or residual.find_residual(text)) or any(ch in text for ch in "[〈〉")
            or bool({"CLASS", "CAMPUS"} & set(deidentify(text)[1])))


def hide_third_party_names(res, out: VerdictOut) -> VerdictOut:
    """모델이 제3자 문구에 가명(〈 〉) 을 썼으면 되돌린 실명이 남지 않게 표시해 둔다 (check 가 고정 문구로 바꾼다). res: LLMResult."""
    others = getattr(out, "others", None)
    if not others or res.unmasked is None:
        return out
    literal = res.unmasked.literal.get("others") or []
    fixed = []
    for i, o in enumerate(others):
        upd = {k: HIDDEN_NAME for k in ("who", "role") if len(literal) != len(others) or "〈" in literal[i][k] or "〉" in literal[i][k]}
        fixed.append(o.model_copy(update=upd) if upd else o)
    return out.model_copy(update={"others": fixed})


def _third_parties(out, valid: set[int], headcount: int) -> list[dict]:
    """인원 안의 이름표만, 이름표마다 처음 것 하나 (이름표 순). 유효한 STATED 근거가 없는 기여는 0 으로 내리고 모델이 쓴 역할 문장도 쓰지 않는다."""
    labels = group_labels(headcount)
    seen: dict[str, dict] = {}
    for o in getattr(out, "others", []):
        label = o.label.strip().upper()
        if label not in labels or label in seen:
            continue
        unsupported = o.contribution > 0 and not any(i in valid for i in o.contribution_ground_idx)
        who, role = norm(o.who), norm(o.role)
        seen[label] = {"label": label, "who": NEUTRAL_WHO if not who or _unfit(who) or "쓰레기" in who else who,
                       "contribution": 0 if unsupported else o.contribution,
                       "role": NO_STATED_ROLE if unsupported else NEUTRAL_ROLE if not role or _unfit(role) else role}
    return [seen[k] for k in labels if k in seen]


def _drop_third_only_bad_quotes(out: VerdictOut, src: dict[str, str]) -> VerdictOut:
    """제3자만 가리키는 틀린 STATED 인용(A·B 와 영역이 가리키지 않는 것)은 먼저 빼고 번호를 다시 매긴다: 교정 호출 없이 그 제3자만 근거를 잃는다.
    A·B 나 영역이 쓰는 틀린 인용은 그대로 둔다 (check 가 BAD_QUOTE 로 교정한다)."""
    third = {i for o in getattr(out, "others", []) for i in o.contribution_ground_idx}
    core = {i for a in out.areas for i in a.ground_idx}
    parties = [p for p in (out.party_a, out.party_b) if p is not None]
    for p in parties:
        core.update(p.contribution_ground_idx, p.behavior_ground_idx)
        if p.repetition and p.repetition_ground_idx is not None:
            core.add(p.repetition_ground_idx)
    drop = {i for i, gd in enumerate(out.grounds)
            if i in third - core and gd.basis == "STATED" and not (gd.ref in src and QUOTE_MIN <= len(norm(gd.quote)) <= QUOTE_MAX and norm(gd.quote) in src[gd.ref])}
    if not drop:
        return out
    new = {old: n for n, old in enumerate(i for i in range(len(out.grounds)) if i not in drop)}

    def remap(idx: list[int]) -> list[int]:
        return [new[i] for i in idx if i in new]

    upd = {
        "grounds": [gd for i, gd in enumerate(out.grounds) if i not in drop],
        "areas": [a.model_copy(update={"ground_idx": remap(a.ground_idx)}) for a in out.areas],
        "others": [o.model_copy(update={"contribution_ground_idx": remap(o.contribution_ground_idx)}) for o in out.others],
    }
    for key, p in (("party_a", out.party_a), ("party_b", out.party_b)):
        if p is not None:
            upd[key] = p.model_copy(update={"contribution_ground_idx": remap(p.contribution_ground_idx), "behavior_ground_idx": remap(p.behavior_ground_idx),
                                            "repetition_ground_idx": new.get(p.repetition_ground_idx)})
    return out.model_copy(update=upd)


def self_behavior_score(base: int, repetition_confirmed: bool) -> int:
    """본인 행동 점수 ('내 행동 돌아보기'): 기본점 + (반복이 별도 유효 인용으로 확인되고 기본점이 20·40·65 면) 10."""
    return base + (REPEAT_BONUS if repetition_confirmed and base in REPEAT_BONUS_BASES else 0)


def _spans(grounds: list[dict], src: dict[str, str]) -> list[tuple[str, int, int] | None]:
    out = []
    for g_ in grounds:
        if g_["basis"] == "STATED" and g_["ref"] in src:
            i = src[g_["ref"]].find(g_["quote"])
            out.append((g_["ref"], i, i + len(g_["quote"])) if i >= 0 else None)
        else:
            out.append(None)
    return out


def _group_ids(spans: list) -> list[int | None]:
    """유효 STATED 근거의 '같은 원문 구간' 묶음 번호. 같은 칸·답에서 구간이 겹치면(같은 인용 포함) 한 묶음이다. 추정(INFERRED)은 None."""
    parent = list(range(len(spans)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i, a in enumerate(spans):
        for j in range(i):
            b = spans[j]
            if a and b and a[0] == b[0] and a[1] < b[2] and b[1] < a[2]:
                parent[find(i)] = find(j)
    return [find(i) if sp else None for i, sp in enumerate(spans)]


def _normalize_areas(out: VerdictOut, valid: set[int]) -> tuple[list[dict], bool]:
    """영역 목록을 9개로 맞춘다. 근거 번호는 유효한 STATED 인덱스만 인정하고, 없으면 판단 불가. 누락·중복이 있으면 complete=False."""
    seen: dict[str, dict] = {}
    dup = False
    for a in out.areas:
        if a.area in seen:
            dup = True
            continue
        idx = sorted({i for i in a.ground_idx if i in valid})
        ok = a.assessable and bool(idx)
        seen[a.area] = {"area": a.area, "assessable": ok, "ground_idx": idx if ok else []}
    complete = all(code in seen for code in AREAS) and not dup
    areas = [seen.get(code, {"area": code, "assessable": False, "ground_idx": []}) for code in AREAS]
    return areas, complete


def _areas_ok(areas: list[dict], gid: list[int | None]) -> bool:
    """ACTUAL_BEHAVIOR 와 다른 인정 영역 하나가 서로 다른 근거(원문 구간)에 연결돼야 한다."""
    by = {a["area"]: a for a in areas if a["assessable"]}
    core = by.get(CORE_AREA)
    if not core:
        return False
    core_groups = {gid[i] for i in core["ground_idx"]}
    return any(any(c != o for c in core_groups for o in {gid[i] for i in by[p]["ground_idx"]}) for p in PARTNER_AREAS if p in by)


def _party(pa, valid: set[int], spans: list) -> tuple[bool, bool, int, bool]:
    """(역할 근거 있음, 행동 근거 충족, 행동 기본점, 반복 확인). 근거 번호는 유효한 STATED 만."""
    role_ok = any(i in valid for i in pa.contribution_ground_idx)
    beh = {i for i in pa.behavior_ground_idx if i in valid}
    beh_ok = pa.behavior_base == 0 or bool(beh)
    rep = False
    r = pa.repetition_ground_idx
    if pa.repetition and r is not None and r in valid and beh:  # 반복은 행동 근거와 겹치지 않는 별도의 유효 인용이어야 한다
        a = spans[r]
        rep = all(not (a[0] == spans[i][0] and a[1] < spans[i][2] and spans[i][1] < a[2]) for i in beh)
    return role_ok, beh_ok, pa.behavior_base, rep


def _self_ground_idx(pa, valid: set[int], repetition_confirmed: bool) -> list[int]:
    """'내 행동 돌아보기' 점수의 바탕이 된 A 의 근거 번호 (유효 STATED 만, 정렬·중복 제거). 기본점 0 이면 비운다.
    반복 인용은 가산이 실제로 붙은 경우에만 넣는다."""
    if pa.behavior_base == 0:
        return []
    idx = {i for i in pa.behavior_ground_idx if i in valid}
    if repetition_confirmed and pa.behavior_base in REPEAT_BONUS_BASES:
        idx.add(pa.repetition_ground_idx)
    return sorted(idx)


def drop_unseen_quotes(res, original: dict[str, str]) -> VerdictOut:
    """모델이 받은 글의 그 칸에도, 가명을 되돌린 인용이 저장 원문의 그 칸에도 없는 인용은 비운다 (STATED 는 check 가 BAD_QUOTE 로 본다).
    check 는 출력 가림 뒤의 글을 보는데, 가리면 뒤바뀐 인용('〈렌〉가 화를 냈어요')도 원문을 가린 글과 같아질 수 있다.
    res: LLMResult. res.unmasked 가 없거나 근거 수가 어긋나면 모두 비운다."""
    out, seen = res.data, res.unmasked
    literal = seen.literal["grounds"] if seen else []
    revealed = seen.revealed["grounds"] if seen else []
    sent = sources(seen.sent["statement"], seen.sent["turns"]) if seen else {}
    aligned = len(out.grounds) == len(literal) == len(revealed)
    grounds = []
    for i, gd in enumerate(out.grounds):
        found = aligned and any(
            q and q in src.get(gd.ref, "")
            for q, src in ((norm(literal[i].get("quote")), sent), (norm(revealed[i].get("quote")), original)))
        grounds.append(gd if found else gd.model_copy(update={"quote": None}))
    return out.model_copy(update={"grounds": grounds})


def check(out: VerdictOut, src: dict[str, str], headcount: int = 2) -> Checked:
    if headcount > 2:
        out = _drop_third_only_bad_quotes(out, src)
    grounds, bad = [], False
    for gd in out.grounds:
        ref_ok = gd.ref is not None and bool(REF_RE.match(gd.ref)) and gd.ref in src
        q = norm(gd.quote)
        quote_ok = ref_ok and QUOTE_MIN <= len(q) <= QUOTE_MAX and q in src[gd.ref]
        if gd.basis == "STATED":
            if not (ref_ok and quote_ok):
                bad = True  # 지어낸 사실일 수 있는 STATED 는 저장하지 않는다
                continue
            grounds.append({"text": gd.text, "basis": "STATED", "ref": gd.ref, "quote": q})
        else:  # 추정: ref·quote 는 있으면 확인하고, 틀리면 비운다
            grounds.append({"text": gd.text, "basis": "INFERRED", "ref": gd.ref if ref_ok else None, "quote": q if quote_ok else None})
    scored = out.result == "SCORED"
    base = {"rubric_version": GROUP_RUBRIC_VERSION if headcount > 2 else RUBRIC_VERSION, "responsibility_others": 0, "others": []}
    deferred = {**base, "result": "DEFERRED", "responsibility_a": None, "responsibility_b": None, "trash_a": None, "trash_b": None, "areas": [], "self_ground_idx": []}
    if not scored:
        return Checked(row={**deferred, "grounds": grounds, "limits": out.limits}, needs_retry=False, downgraded=False)
    # 안전 단서 보류는 어떤 교정 분기(BAD_QUOTE 등)보다 먼저 적용한다: 교정 호출로 안전 신호가 사라진 응답이 점수·이별 카드가 되지 않게
    safety = any(a.area == "SAFETY_SIGNAL" and a.assessable for a in out.areas)
    if safety:  # 안전 단서가 있으면 점수는 안전 절차에 맡긴다 (교정 호출 없이 보류)
        return Checked(row={**deferred, "grounds": grounds, "limits": SAFETY_DEFERRED + out.limits}, needs_retry=False, downgraded=True)
    # 모델이 낸 근거 번호는 '모델이 낸 grounds 목록' 기준이다. 걸러진(저장하지 않는) STATED 가 있으면 번호가 어긋나므로 bad 일 때는 번호 검증을 하지 않고 교정한다.
    if bad:
        return Checked(row={**deferred, "grounds": grounds, "limits": INSUFFICIENT + out.limits}, needs_retry=True, downgraded=True, reasons=("BAD_QUOTE",))
    spans = _spans(grounds, src)
    valid = {i for i, sp in enumerate(spans) if sp}
    gid = _group_ids(spans)
    reasons: list[str] = []
    if len({gid[i] for i in valid}) < MIN_DISTINCT_STATED:
        reasons.append("FEW_GROUNDS")
    areas, complete = _normalize_areas(out, valid)
    if not complete:
        reasons.append("AREAS_INCOMPLETE")
    counted = [a for a in areas if a["assessable"] and a["area"] in (CORE_AREA, *PARTNER_AREAS)]
    if len(counted) < MIN_AREAS or CORE_AREA not in {a["area"] for a in counted}:
        reasons.append("FEW_AREAS")
    elif not _areas_ok(areas, gid):
        reasons.append("AREA_LINK")
    pa, pb = _party(out.party_a, valid, spans), _party(out.party_b, valid, spans)
    if not (pa[0] and pb[0]):
        reasons.append("PARTY_GROUNDS")
    if not (pa[1] and pb[1]):
        reasons.append("BEHAVIOR_GROUNDS")
    thirds = _third_parties(out, valid, headcount) if headcount > 2 else []
    split = None if reasons else people_split(out.party_a.contribution, out.party_b.contribution, [t["contribution"] for t in thirds])
    if not reasons and split is None:  # 모두(양쪽·제3자) 기여 0: 비율을 만들 수 없다 (0 을 임의로 나누지 않는다). 교정으로 해결되는 문제가 아니다
        return Checked(row={**deferred, "grounds": grounds, "limits": INSUFFICIENT + out.limits}, needs_retry=False, downgraded=True)
    if reasons:
        # 거짓 인용은 아니므로 grounds 는 저장한다 (STATED 는 모두 검증됨)
        return Checked(row={**deferred, "grounds": grounds, "limits": INSUFFICIENT + out.limits}, needs_retry=True, downgraded=True, reasons=tuple(reasons))
    others = [{"label": t["label"], "who": t["who"], "role": t["role"], "percent": p} for t, p in zip(thirds, split[2], strict=True)]
    row = {**base, "result": "SCORED", "responsibility_a": split[0], "responsibility_b": split[1],
           "responsibility_others": sum(split[2]), "others": others,
           "trash_a": self_behavior_score(pa[2], pa[3]), "trash_b": self_behavior_score(pb[2], pb[3]),
           "grounds": grounds, "areas": areas, "limits": out.limits,
           "self_ground_idx": _self_ground_idx(out.party_a, valid, pa[3])}
    return Checked(row=row, needs_retry=False, downgraded=False)


# ---------------------------------------------------------------- 양측 진술 비교 (COMPARE, T3-12)
# 근거 참조는 화자를 가른다: `A:<칸>` / `B:<칸>` (event|own_view|partner_view|background). 위의 SOLO 참조(`S:`·`T:`)와 형식이 달라 서로 섞이지 않는다.
# 항목마다: 참조는 그 화자의 비어 있지 않은 칸을 가리켜야 한다 (없는 칸·빈 칸·question 칸·`S:`/`T:` 형식은 항목을 버린다).
#   agree · differ: A 와 B 양쪽 근거가 모두 있어야 한다 (한쪽 진술만으로 '일치'·'차이'를 만들 수 없다).  unknown: 근거가 한 화자만이어도 된다.
# 항목 문장이 어느 진술의 원문 24자 이상을 그대로 담으면 버린다 (상대 원문 인용 금지). 서버는 결과에 근거를 싣지 않는다.
# 의미 있는 두 사람 비교(agree 또는 differ 가 하나 이상 남음)가 없으면 보류(HELD)다.
COMPARE_REF_RE = re.compile(r"^[AB]:(?:event|own_view|partner_view|background)$")
COMPARE_COPY_LEN = 24
HELD_NOTE = "양쪽 진술만으로는 두 사람에게 함께 보여 줄 만한 비교를 만들지 못했어요. 비교를 보류해요."
COMPARE_LIMITS = "각자 쓴 글만으로 정리한 참고용 비교이며 누가 옳은지 판단하지 않아요. 법적 판단이나 심리 진단이 아니에요."


def compare_sources(a: dict, b: dict) -> dict[str, str]:
    """`A:<칸>`·`B:<칸>` → 공백 정리한 (마스킹된) 원문. 비어 있는 칸과 question 칸은 들어가지 않는다."""
    out = {f"A:{f}": norm(a.get(f)) for f in FACT_FIELDS if norm(a.get(f))}
    out.update({f"B:{f}": norm(b.get(f)) for f in FACT_FIELDS if norm(b.get(f))})
    return out


def _copies(text: str, sources: dict[str, str]) -> bool:
    t = norm(text)
    return any(t[i:i + COMPARE_COPY_LEN] in src for i in range(0, max(0, len(t) - COMPARE_COPY_LEN + 1)) for src in sources.values())


def validate_compare(out, a: dict, b: dict, masked: tuple[dict, dict], unmasked) -> dict:
    """모델의 CompareOut 을 화자별로 검증해 저장할 모양으로 돌려준다: {"result": "DONE"|"HELD", "body": {"agree": [문장], "differ": [...], "unknown": [...]}, "dropped": n}.
    dropped = 검증에 실패해 버린 항목 수 (내용 없음, 로그용).
    masked: a·b 를 전송 경계와 같은 방식으로 가린 사본. 모델은 가린 글을 받으므로 복사 검사는 원문과 이 사본 둘 다에 한다 (가명이 없는 호출도).
    unmasked: LLMResult.unmasked. 출력 가림이 베낀 구간을 끊을 수 있어 가리기 전 문장도 모델이 받은 글과 대조한다. 없으면 항목을 모두 버린다."""
    src = compare_sources(a, b)
    sent = compare_sources(*masked)
    wire = compare_sources(unmasked.sent["a"], unmasked.sent["b"]) if unmasked else {}
    dropped = 0

    def copied_before_masking(section: str, i: int, count: int) -> bool:
        if not unmasked:
            return True
        literal, tight, revealed = (v[section] for v in (unmasked.literal, unmasked.tight, unmasked.revealed))
        if not len(literal) == len(tight) == len(revealed) == count:
            return True
        return _copies(literal[i]["text"], wire) or _copies(tight[i]["text"], wire) or _copies(revealed[i]["text"], src)

    def keep(section: str, need_both: bool) -> list[str]:
        nonlocal dropped
        kept = []
        items = getattr(out, section)
        for i, it in enumerate(items):
            refs = list(dict.fromkeys(it.evidence))
            speakers = {r[0] for r in refs}
            ok = bool(refs) and all(COMPARE_REF_RE.match(r) and r in src for r in refs)
            ok = ok and (speakers == {"A", "B"} if need_both else bool(speakers))
            text = norm(it.text)  # 공백을 정리하면 번호 같은 식별 신호가 새로 생길 수 있어 저장할 글로 다시 본다
            ok = ok and not copied_before_masking(section, i, len(items))
            if ok and not (_copies(text, src) or _copies(text, sent) or residual.find_residual(text)):
                kept.append(text)
            else:
                dropped += 1
        return list(dict.fromkeys(kept))

    agree, differ, unknown = keep("agree", True), keep("differ", True), keep("unknown", False)
    if out.held or not (agree or differ):
        return {"result": "HELD", "body": {"agree": [], "differ": [], "unknown": []}, "dropped": dropped}
    return {"result": "DONE", "body": {"agree": agree, "differ": differ, "unknown": unknown}, "dropped": dropped}


def finish_compare(checked: dict, a: dict, b: dict, aliases, masked: tuple[dict, dict]) -> dict:
    """validate_compare() 를 통과한 문장에서 이름을 '아무개' 로 바꾸고 다시 확인한다. aliases: pseudonym.Aliases (이름이 없던 호출은 None → 그대로).
    masked: a·b 를 전송 경계와 같은 방식으로 가린 사본 ('[이름]' 이 든, 실제로 보낸 꼴을 맞추는 데 쓴다).
    버리는 문장: 서로 다른 이름이 둘 이상(누가 누군지 알 수 없다. 바꾼 이름과 '[이름]' 이 함께 있는 것도), 바꾼 문장이 진술 원문을 24자 이상 담음,
    가명을 씌운 원문·보낸 꼴과 24자 이상 같음(가명 중간에서 잘린 복사, 가명 안에 공백을 넣은 복사 포함), 식별 신호가 남음. agree·differ 가 모두 비면 HELD."""
    if aliases is None:
        return checked
    src = compare_sources(a, b)
    hidden = aliases.hide(src)
    sent = aliases.hide(compare_sources(*masked))
    dropped = checked["dropped"]

    def keep(texts: list[str]) -> list[str]:
        nonlocal dropped
        kept = []
        for t in texts:
            neutral, names = aliases.anonymize(t)
            mixed = names > 1 or (names and "[이름]" in neutral)
            plain = aliases.hide(t)
            tight = aliases.tighten(plain)  # 공백을 붙이면 짧아져 24자 복사를 놓칠 수 있어 붙이기 전 글도 본다
            if mixed or _copies(neutral, src) or any(_copies(x, y) for x in (plain, tight) for y in (hidden, sent)) or residual.find_residual(neutral):
                dropped += 1
            else:
                kept.append(norm(neutral))
        return list(dict.fromkeys(kept))

    body = {k: keep(v) for k, v in checked["body"].items()}
    if checked["result"] == "HELD" or not (body["agree"] or body["differ"]):
        return {"result": "HELD", "body": {"agree": [], "differ": [], "unknown": []}, "dropped": dropped}
    return {"result": "DONE", "body": body, "dropped": dropped}
