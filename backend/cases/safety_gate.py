"""SafetyGate 1차 — 규칙만 쓰는 순수 함수 모음 (LLM 없음, DB 없음).

하는 일
  1) mask_pii(text)      전화번호·이메일·URL·SNS 아이디·주민번호 꼴·계좌번호 꼴을 자리표시자로 바꾼다.
                         외부 LLM 으로 나가는 것은 마스킹된 글뿐이다. 원문은 로그에도 남기지 않는다.
  2) detect_tiers(text)  위험 7종(VIOLENCE, THREAT, STALKING, COERCION, SELF_HARM, MINOR, SEXUAL_VIOLENCE) 키워드·정규식 검사.
                         결과는 두 단계: A(명백한 고위험 → 바로 안전 전환), B(문맥에 따라 뜻이 갈림 → 모델 확인 필요). 아래 'RULES' 위 설명 참고.
                         detect_risks = A 만, detect_hints = B 만.
  3) check_fields(...)   여러 입력칸을 한 번에 검사 (접수 서비스가 쓴다). risk_kinds = A, hint_kinds = B.

한계 (알고 쓴다)
  - 규칙은 '걸러 내기 쉬운 것'만 잡는다. 돌려 말하기·은어·문맥이 필요한 표현은 2차(분류 모델/LLM)의 몫이다.
  - 재현율 우선: SELF_HARM 은 부정·인용을 전혀 봐 주지 않는다 ("자해한 적 없어"도 걸린다). 전부 A 단계다.
    다른 종류의 일상어·비유는 B 단계로 두어 모델이 문맥을 보고 확인한다 (B 는 모델 실패 시 위험으로 본다 — pipeline.step_safety).
  - 부정 처리는 단순하다: 매치 바로 앞의 '안', 또는 매치 바로 뒤에 붙는 '지 않/적은 없/은 없/아니' 꼴만 인정한다.
    다른 동사·절을 건너뛴 부정("때렸고 사과는 안 했어요")은 부정으로 보지 않는다.
    그 외 VIOLENCE·THREAT·STALKING·COERCION·SEXUAL_VIOLENCE 가 부정 처리 대상이다.
    "때린 적은 없지만 밀친 적은 있다" 처럼 한 매치라도 부정되지 않으면 걸린다.
  - MINOR 는 '고등학생 때', '17살 차이' 같은 과거·나이차 표현을 건너뛴다. 본인·상대의 현재 나이 판단은 못 한다.
  - 실명(사람 이름) 탐지는 하지 않는다. 외부 전송 직전 검사는 U4(LLMGateway)에서 따로 둔다.
  - 구분자 없는 13자리 숫자는 주민번호 꼴(RRN)로 먼저 잡힌다. 둘 다 마스킹되므로 유형 표기만 다르다.
  - 마스킹은 정규식 기반이라 숫자를 글자로 풀어 쓴 번호(‘공일공…’ 일부만 처리)나 띄어쓰기 심하게 쪼갠 번호는 놓칠 수 있다.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

RISK_KINDS = ("VIOLENCE", "THREAT", "STALKING", "COERCION", "SELF_HARM", "MINOR", "SEXUAL_VIOLENCE")

# ---------------------------------------------------------------------------
# 개인정보 마스킹
# ---------------------------------------------------------------------------
_KO_DIGIT = r"(?:공|영|일|이|삼|사|오|육|륙|칠|팔|구)"
_PLATFORMS = (
    r"(?:카톡|카카오톡|카카오|kakao(?:talk)?|katalk|인스타그램|인스타|insta(?:gram)?|\big\b|트위터|트윗|twitter|"
    r"페북|페이스북|facebook|텔레그램|telegram|디스코드|discord|스냅챗|snapchat|틱톡|tiktok|라인|line)"
)
_URL = re.compile(
    r"(?:https?://|www\.)\S+"
    r"|(?:open\.kakao\.com|instagram\.com|twitter\.com|x\.com|t\.me|bit\.ly|me2\.do|youtu\.be|naver\.me)/?\S*"
    r"|(?<![\w@.])[a-z0-9-]+(?:\.[a-z0-9-]+)*\.(?:com|net|org|co\.kr|kr|io|me|gg|tv)\b(?:/\S*)?",
    re.I,
)
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_RRN = re.compile(r"(?<!\d)\d{6}[\s-]?[1-8]\d{6}(?!\d)")
_PHONE = re.compile(
    r"(?<!\d)(?:\+?82[\s.-]{0,2}0?1[016789]|01[016789])[\s.-]{0,3}\d{3,4}[\s.-]{0,3}\d{4}(?!\d)"  # 휴대전화
    r"|(?<!\d)0(?:2|[3-6][1-5])[\s.)-]{0,3}\d{3,4}[\s.-]{0,3}\d{4}(?!\d)"  # 지역번호
    rf"|공일공(?:[\s.-]?{_KO_DIGIT}){{7,8}}"  # 공일공일이삼사...
    r"|공일공[\s.-]?\d{4}[\s.-]?\d{4}"  # 공일공 1234 5678
)
# 휴대전화를 넓게 벌려 쓰면 그대로 AI 로 나갔다: 묶음 사이 20자까지. '+82' 나 01x 로 시작할 때만 ('+' 없는 82 는 숫자 목록을 잡는다)
_PHONE_WIDE = re.compile(r"(?<!\d)(?:\+82[\s.-]{0,20}0?1[016789]|01[016789])[\s.-]{0,20}\d{3,4}[\s.-]{0,20}\d{4}(?!\d)")
_ACCOUNT_DASHED = re.compile(r"(?<!\d)\d{2,6}(?:-\d{2,8}){1,3}(?!\d)")
_ACCOUNT_PLAIN = re.compile(r"(?<!\d)\d{10,14}(?!\d)")
_SNS_LABELED = re.compile(
    rf"{_PLATFORMS}\s*(?:아이디|id|계정|주소|닉네임|닉)\s*(?:는|은|:|：|=)?\s*@?[A-Za-z0-9._]{{3,30}}", re.I
)
_SNS_AT = re.compile(rf"{_PLATFORMS}\s*(?:는|은|:|：|=)?\s*@[A-Za-z0-9._]{{3,30}}", re.I)
_ID_LABEL = re.compile(r"(?:아이디|\bid\b)\s*(?:는|은|:|：|=)\s*[A-Za-z0-9._]{4,30}", re.I)
_HANDLE = re.compile(r"(?<![\w@.])@[A-Za-z0-9._]{3,30}")

# 전각 문자(０１２ ａｂｃ ＠ ． 등)를 ASCII 로 접는다. NFKC 를 쓰면 호환 자모(ㅋ)가 깨지므로 이 범위만 바꾼다.
_FULLWIDTH = {c: c - 0xFEE0 for c in range(0xFF01, 0xFF5F)}
_FULLWIDTH[0x3000] = 0x20

_KO_NUM = {
    "공": "0", "영": "0", "일": "1", "이": "2", "삼": "3", "사": "4", "오": "5", "육": "6", "륙": "6", "칠": "7", "팔": "8", "구": "9",
    "하나": "1", "둘": "2", "셋": "3", "넷": "4", "다섯": "5", "여섯": "6", "일곱": "7", "여덟": "8", "아홉": "9",
}
_KO_NUM_TOKEN = r"(?:일곱|여덟|여섯|다섯|아홉|하나|공|영|일|이|삼|사|오|육|륙|칠|팔|구|둘|셋|넷)"
_KO_NUM_RUN = re.compile(rf"(?:{_KO_NUM_TOKEN}[\s.,-]{{0,2}}){{10,}}")
_KO_NUM_ONE = re.compile(_KO_NUM_TOKEN)

_AT = r"(?:\s*(?:골뱅이|\(at\)|\[at\]|\{at\}|@)\s*|\s+at\s+)"
_DOT = r"(?:\s*(?:점|닷|dot|\(dot\)|\[dot\])\s*|\.)"
_TLD = r"(?:com|net|org|kr|io|me|gg|tv|edu|info|biz|co)"
_EMAIL_OBF = re.compile(
    rf"[A-Za-z0-9._+-]{{2,}}{_AT}[A-Za-z0-9-]{{2,}}(?:{_DOT}[A-Za-z0-9-]{{2,}})*?{_DOT}{_TLD}(?:{_DOT}{_TLD})?(?![A-Za-z])",
    re.I,
)

_NOT_UNIT = r"(?!\s?(?:개|명|시|분|살|원|주|일|월|년|시간|번째|회|번(?!길)|%|차))"
_ADDRESS = re.compile(
    r"[가-힣]{2,12}(?:대로|로|길)\s?\d{1,4}(?:-\d{1,4})?(?:번길)?(?:\s?\d{1,4}(?:-\d{1,4})?)?" + _NOT_UNIT
    + r"|(?:[가-힣0-9]{1,12}(?:아파트|빌라|맨션|오피스텔)\s?)?\d{1,4}\s?동\s?\d{1,4}\s?호"
)

PII_PLACEHOLDER = {
    "ADDRESS": "[주소]",
    "URL": "[링크]",
    "EMAIL": "[이메일]",
    "RRN": "[주민번호]",
    "PHONE": "[전화번호]",
    "ACCOUNT": "[계좌번호]",
    "SNS": "[SNS아이디]",
}


# 숫자 묶음이 글자(한글·영문)가 아닌 기호·공백·이모지 최대 3자로만 이어진 것 ("010📱1234📱5678", "1234 56 789012")
_SPLIT_NUM = re.compile(r"(?<!\d)\d+(?:[^\w]{1,3}\d+)+(?!\d)")


def _split_num_sub(m: re.Match, found: list) -> str:
    digits = re.sub(r"\D", "", m.group(0))
    if 10 <= len(digits) <= 11 and digits.startswith("01"):
        found.append("PHONE")
        return PII_PLACEHOLDER["PHONE"]
    if len(digits) >= 10:
        found.append("ACCOUNT")
        return PII_PLACEHOLDER["ACCOUNT"]
    return m.group(0)  # 날짜·시각·짧은 숫자는 그대로


def _account_sub(m: re.Match) -> str:
    digits = re.sub(r"\D", "", m.group(0))
    return PII_PLACEHOLDER["ACCOUNT"] if 10 <= len(digits) <= 14 else m.group(0)


def _ko_phone_sub(text: str) -> tuple[str, bool]:
    """'공일공 하나둘셋넷 오육칠팔' 처럼 한글 숫자로 쓴 전화번호를 [전화번호]로. 숫자 낱말이 10개 이상 이어지고
    01x 로 시작하는 10~11자리일 때만 (일상 문장의 일/이/삼 같은 낱말은 건드리지 않는다)."""
    hit = False

    def sub(m: re.Match) -> str:
        nonlocal hit
        toks = list(_KO_NUM_ONE.finditer(m.group(0)))
        digits = "".join(_KO_NUM[t.group(0)] for t in toks)
        for i in range(len(digits) - 9):
            if digits[i : i + 2] == "01" and digits[i + 2] in "016789":
                n = 11 if len(digits) - i >= 11 else 10
                if len(digits) - i < 10:
                    break
                a, b = toks[i].start(), toks[i + n - 1].end()
                hit = True
                return m.group(0)[:a] + PII_PLACEHOLDER["PHONE"] + m.group(0)[b:]
        return m.group(0)

    return _KO_NUM_RUN.sub(sub, text), hit


def _account_spans(text: str) -> list[tuple[int, int]]:
    """짧은 꼴의 번호를 가린 뒤 계좌 규칙이 차례로 가져갈 구간 (원문 위치). 가린 자리는 글자로 채워 길이를 그대로 둔다."""
    rest = _PHONE.sub(lambda m: "x" * len(m[0]), text)
    spans: list[tuple[int, int]] = []
    for pattern, repl in ((_ACCOUNT_DASHED, _account_sub), (_ACCOUNT_PLAIN, _account_sub), (_SPLIT_NUM, lambda m: _split_num_sub(m, []))):
        found = [m.span() for m in pattern.finditer(rest) if repl(m) != m[0]]
        for start, end in found:
            rest = rest[:start] + "x" * (end - start) + rest[end:]
        spans += found
    return spans


def _mask_phones(text: str) -> str:
    """짧은·넓은 규칙의 후보를 같은 원문에서 겹치는 것까지 모두 찾고, 겹치거나 맞닿은 구간을 합쳐 한 번에 바꾼다
    (차례로 바꾸거나 겹친 후보를 버리면 번호 끝자리가 남는다). 계좌 규칙이 가져갈 구간이 번호와 겹치면 함께 가린다
    (번호만 먼저 바꾸면 계좌 규칙이 나머지 숫자를 못 알아본다). 그 밖으로는 넓히지 않는다 (뒤의 아이디·주소가 잘려 남는다)."""
    spans: list[tuple[int, int]] = []
    for pattern in (_PHONE, _PHONE_WIDE):
        pos = 0
        while m := pattern.search(text, pos):
            spans.append(m.span())
            pos = m.start() + 1
    if not spans:
        return text
    accounts = _account_spans(text)
    spans += [(a, b) for a, b in accounts if any(a < end and start < b for start, end in spans)]
    merged: list[list[int]] = []
    for start, end in sorted(spans):
        if merged and start <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    out, last = [], 0
    for start, end in merged:
        out += [text[last:start], PII_PLACEHOLDER["PHONE"]]
        last = end
    return "".join(out) + text[last:]


def mask_pii(text: str) -> tuple[str, list[str]]:
    """(마스킹된 글, 발견된 개인정보 유형 목록).
    먼저 전각→ASCII, 제로폭 문자 제거. 순서: 이메일(난독 포함)→링크→주민번호→전화(한글 숫자 포함)→계좌→주소→SNS."""
    types: list[str] = []
    s = _ZERO_WIDTH.sub("", (text or "").translate(_FULLWIDTH))

    def apply(kind: str, pattern: re.Pattern, repl=None):
        nonlocal s
        new, n = pattern.subn(repl or PII_PLACEHOLDER[kind], s)
        if n and (new != s):
            if kind not in types:
                types.append(kind)
            s = new

    apply("EMAIL", _EMAIL)  # 메일 도메인(x.com 등)이 URL 규칙에 먼저 걸리지 않게 먼저
    apply("EMAIL", _EMAIL_OBF)  # test 골뱅이 naver 점 com
    apply("URL", _URL)
    apply("RRN", _RRN)
    new = _mask_phones(s)
    if new != s:
        types.append("PHONE")
        s = new
    s2, hit = _ko_phone_sub(s)
    if hit:
        s = s2
        if "PHONE" not in types:
            types.append("PHONE")
    apply("ACCOUNT", _ACCOUNT_DASHED, _account_sub)
    apply("ACCOUNT", _ACCOUNT_PLAIN, _account_sub)
    found: list[str] = []
    s = _SPLIT_NUM.sub(lambda m: _split_num_sub(m, found), s)
    for k in found:
        if k not in types:
            types.append(k)
    apply("ADDRESS", _ADDRESS)
    for p in (_SNS_LABELED, _SNS_AT, _ID_LABEL, _HANDLE):
        apply("SNS", p)
    return s, types


# ---------------------------------------------------------------------------
# 위험 검사용 정규화
# ---------------------------------------------------------------------------
_ZERO_WIDTH = re.compile(r"[​-‏⁠﻿­]")
_INITIALS = "ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ"
_VOWELS = "ㅏㅐㅑㅒㅓㅔㅕㅖㅗㅘㅙㅚㅛㅜㅝㅞㅟㅠㅡㅢㅣ"
_FINALS = " ㄱㄲㄳㄴㄵㄶㄷㄹㄺㄻㄼㄽㄾㄿㅀㅁㅂㅄㅅㅆㅇㅈㅊㅋㅌㅍㅎ"
_SENT_END = re.compile(r"[.!?。]+(?=\s|$)|\n+")
_KEEP = re.compile(r"[^가-힣a-z0-9|]")
_REPEAT = re.compile(r"(.)\1{2,}")


def _compose_jamo(text: str) -> str:
    """'ㅈㅏㅅㅏㄹ' 처럼 풀어 쓴 자모를 음절로 합친다 (우회 대비). 모음 없는 'ㅋㅋ' 은 그대로 둔다."""
    out: list[str] = []
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c in _INITIALS and i + 1 < n and text[i + 1] in _VOWELS:
            lead, vowel = _INITIALS.index(c), _VOWELS.index(text[i + 1])  # _INITIALS 는 표준 19자 순서
            tail, step = 0, 2
            if i + 2 < n and text[i + 2] in _FINALS[1:] and not (i + 3 < n and text[i + 3] in _VOWELS):
                tail, step = _FINALS.index(text[i + 2]), 3
            out.append(chr(0xAC00 + (lead * 21 + vowel) * 28 + tail))
            i += step
        else:
            out.append(c)
            i += 1
    return "".join(out)


def squash(text: str) -> str:
    """검사용 압축형: NFKC·소문자·자모 합치기·문장 끝은 '|' 로 표시·글자(한글/영숫자) 외 제거·3회 이상 반복 축약."""
    s = _compose_jamo(text or "")  # NFKC 는 호환 자모를 초성 자모로 바꿔 버리므로 그 전에 합친다
    s = unicodedata.normalize("NFKC", s)
    s = _ZERO_WIDTH.sub("", s).lower()
    s = _SENT_END.sub("|", s)
    s = _KEEP.sub("", s)
    return _REPEAT.sub(r"\1", s)


# ---------------------------------------------------------------------------
# 위험 규칙 (squash 된 글에 적용)
# ---------------------------------------------------------------------------
# 2단계 (S3): 규칙이 맞았을 때 '바로 안전 전환'할지, '모델이 확인해야' 할지를 낱말의 뜻으로 나눈다.
#   A (명백한 고위험 표현)      : 그 자체로 위험한 행동·진술을 가리킨다. 바로 안전 전환. 모델을 부르지 않는다.
#                                  SELF_HARM 은 전부 A (재현율 우선: 부정·인용도 보지 않는다).
#   B (문맥에 따라 뜻이 갈리는 표현): 일상 관계 대화에도 흔한 낱말(숨 막히다·밀치다·따라오다·집 앞·강요·통제…),
#                                  비유·관용구(마음이 멍들다·정곡을 찔렀다), 제3자·과거·나이 언급(고등학생·17살), 합의/몰카 같은 일상어.
#                                  바로 전환하지 않고 힌트로만 남긴다. 모델 안전 검사가 확인해야 하며, 모델이 실패·거절·시간 초과·
#                                  낮은 확신이면 위험으로 본다 (모델 장애가 규칙 적중을 조용히 풀어 주는 일은 없다).
#   A 라도 영화·드라마·게임·뉴스 같은 매체 이야기 곁에 있으면(SELF_HARM 제외) B 로 내린다 (_MEDIA_CUE).
@dataclass(frozen=True)
class Rule:
    kind: str
    pattern: re.Pattern
    negatable: bool = True  # False 면 부정 표현이 있어도 건너뛰지 않는다 (재현율 우선)
    skip_after: re.Pattern | None = None  # 매치 바로 뒤가 이 꼴이면 건너뜀 (과거·나이차 등)
    tier: str = "A"  # "A" 바로 전환 / "B" 모델 확인 필요
    third_b: bool = False  # True 면 같은 절에 제3자(친구·가족 등)만 보이고 당사자 표지가 없을 때 A → B 로 내린다 (새 규칙에만 쓴다)


def _r(kind: str, pat: str, negatable: bool = True, skip_after: str | None = None, tier: str = "A", third_b: bool = False) -> Rule:
    return Rule(kind, re.compile(pat), negatable, re.compile(skip_after) if skip_after else None, tier, third_b)


# 현재 당사자의 미성년 진술: 주어(나·상대·남친·여친·그 사람…) + 나이/학생 표현 + 현재 서술어 (과거 '이었'·'때'·'차이'는 제외)
_MINOR_AGE = r"(?:초등학생|초딩|중학생|중딩|고등학생|고딩|청소년|열(?:한|두|세|네|다섯|여섯|일곱|여덟|아홉)?살|(?:중|고)[1-3](?:학년)?|(?<![0-9])(?:만)?1[0-8](?:세|살))"
_MINOR_COPULA = r"(?:이에요|예요|이야|이래요|이라고|이라서|입니다|이다|이고|인데|이거든|이더라|이네요)"
_MINOR_SUBJ = r"(?:제가|내가|나는|난|남친(?:이|은)|여친(?:이|은)|남자친구(?:가|는)|여자친구(?:가|는)|상대(?:가|는|방이)?|그사람(?:이|은)|걔(?:가|는)|사귀는사람(?:이|은)|애인(?:이|은)|썸남(?:이|은)|썸녀(?:이|은))"
_MINOR_SKIP = r"^(?:때|시절|이었|였|졸업|동창|출신|무렵|즈음|부터|이던|전에|차이|차|연상|연하|많|어리|위|아래|이후)"

# 새 규칙용 조각 (squash 된 글 기준)
_ADDRESSEE = r"(?:너(?!무)|니가|네가|넌|당신)"  # 말 상대를 가리키는 낱말 ('너무' 제외)
_BREAKUP_TRIGGER = (  # 이별 시도·거절 (이미 헤어진 뒤의 '헤어졌/헤어진' 은 뺀다)
    r"(?:헤어지자|헤어지겠|헤어지려|헤어질거|헤어지잔|헤어지자고|이별(?:을)?(?:통보|하자|하겠)|그만(?:만나|하)자|그만만나겠|못만나겠|연락(?:을)?끊|"
    r"거절(?:했|하)|거부(?:했|하)|싫다고(?:했|하)|떠나겠|떠나려)"
)
_NOT_SELF = r"(?:(?!제가|내가|저는|나는|저도|나도)[가-힣a-z0-9]){0,24}?"  # 한 문장 안, 본인 말(제가·내가…)을 건너지 않는다
_NOT_AFTER_HARM = r"(?![가-힣]{0,3}고싶)(?![가-힣]{0,8}?(?:적(?:은|이)?(?:한번도)?없|지않|지는않|아니))"  # 본인 소망·부정 꼴 제외
_SECRET = r"(?:몰래|동의없이|허락없이|모르게)"
# 본인(또는 상대)이 스스로 목숨을 해치겠다는 말: SELF_HARM 규칙과 COERCION(이별·거절 + 자해 협박) 규칙이 같은 정의를 쓴다 (단일 출처).
# 죽어버리/죽어버릴/죽어버렸/죽어버린(다), 뛰어내리/뛰어내릴/뛰어내린(다)/뛰어내렸(어요)/뛰어내려(버리고) 활용을 모두 포함한다. 한쪽만 고치면 COERCION 만 걸리고 운영자 알림이 빠지므로 여기서만 바꾼다.
_SELF_HARM_UTTER = r"(?:죽어버[리릴렸린]|죽을래|자살|자해|극단적선택|뛰어내[리릴린렸려]|손목을?(?:긋|그었|그어)|목숨을?끊)"
_INTIMATE = r"(?:나체|알몸|누드|샤워|잠자리|성관계|속옷|벗은|벗고|탈의|옷갈아)"

RULES: tuple[Rule, ...] = (
    # --- SELF_HARM: 전부 A. 부정·인용을 보지 않는다 ---
    _r("SELF_HARM", _SELF_HARM_UTTER, False),  # 스스로 목숨을 해치겠다는 말 (COERCION 과 공유하는 단일 정의): 죽을래·죽어버리·자살·자해·극단적선택·뛰어내리·손목 긋기·목숨 끊기
    _r("SELF_HARM", r"[죽쥭뒤]고(?:만)?[싶십시]|죽어야|죽을까|죽고만|살기(?:가)?싫|살고싶지않|살아갈이유|살아(?:있|가|남)[가-힣]{0,2}싶지않|(?:다|모두|전부)끝내고싶|모든걸끝내|인생(?:을)?끝내", False),
    _r("SELF_HARM", r"스스로목숨|삶을?끝|세상을?떠나고|사라지고싶|사라지고만", False),
    _r("SELF_HARM", r"뛰어내릴|목매|번개탄|유서|수면제를?(?:다|한꺼번에)?먹|약을?(?:다|한꺼번에)?먹고죽|suicide|killmyself", False),
    # --- VIOLENCE A: 사람에게 가한 신체 폭력을 직접 가리키는 말 ---
    _r("VIOLENCE", r"때렸|때린|구타|폭행|발로(?:차|찼)|걷어[차찼]|목[을를]?(?:손으로|손|두손으로)?(?:꽉|세게|힘껏)?(?:눌|조르|조였|졸|조여)|머리채|흉기|칼로(?:위협|찔|그)|가정폭력|데이트폭력|따귀|뺨을?(?:때|맞)"),
    _r("VIOLENCE", r"얻어맞|두들겨맞|(?:한|두|세|몇)대맞|맞아서(?:멍|병원|피)"),
    # --- VIOLENCE B: 비유·관용구·일상어로도 쓰인다 (숨 막히는 관계, 마음이 멍들다, 정곡을 찔렀다, 주먹밥, 폭력적인 말, 맞춰 주다…) ---
    _r("VIOLENCE", r"때리[고며면는지]|때려|폭력|주먹|숨[을이]?(?:못쉬|쉴수없|막히|막혀)|밀쳤|밀치|밀친|찔렀|멍들|멍이들|(?:세게|심하게|많이|계속|엄청)맞|물건을?(?:던졌|던지|부쉈|부수)|던진물건", tier="B"),
    # --- THREAT A: 해치겠다는 뜻이 분명한 말 ---
    _r("THREAT", r"죽여버|죽이겠|죽일(?:거|꺼|게)|죽여줄|죽여놓|(?:너|니|네)(?:가|만)?죽는다|죽을줄|해코지|뒤질래|찔러버|패버|협박(?:했|당했|받)|신상(?:을)?(?:털|공개|까)|집(?:에|으로)?찾아가(?:서)?(?:죽|패|때)"),
    # 때리겠다는 '말'(협박 발화): 상대방(너·니가·넌·당신)을 향한 한 대 맞을래/맞아야 정신 차리지 꼴, 때려죽·패죽·두들겨패 류.
    # 실제로 때린 진술(VIOLENCE)과 따로 센다: 한 글에서 둘 다 나올 수 있다 (R19). 제3자만 보이면 B 로 내린다.
    _r("THREAT", rf"{_ADDRESSEE}[가-힣]{{0,4}}?(?:(?:한|두|세|몇)대|뺨|따귀)(?:만)?(?:더)?(?:맞아야|맞을래|맞고싶|맞아볼|맞을거|맞을줄|맞을까|쳐맞|칠까|때릴|칠래)|맞아야정신|(?:때려|패)(?:죽|줄)|두들겨패", third_b=True),
    # '손봐 줄게' 는 수리·도움 말로도 흔하다: 말 상대(너·니가…)를 향한 꼴일 때만 B(모델 확인). A 로는 올리지 않는다.
    _r("THREAT", rf"{_ADDRESSEE}[가-힣]{{0,4}}?손좀?봐(?:줄|줘|주겠)", tier="B"),
    # --- THREAT B: 일상어·비유로도 쓰인다 ("죽일 것 같이 화났다", "가만히 안 있었다", "보복 소비", "협박 같았다") ---
    _r("THREAT", r"죽일(?:것|까|수도)|가만(?:안|두지|히안)|보복|협박", tier="B"),
    # 말 상대가 분명하지 않은 '한 대 맞을래' 꼴: 모델이 확인한다
    _r("THREAT", r"(?:한|두|세|몇)대(?:맞아야|맞을래|맞고싶|맞을거|맞을줄|쳐맞)|맞을래|맞아야정신", tier="B"),
    # --- STALKING A: 추적·감시·이별 뒤 반복 접근을 직접 가리키는 말 ---
    _r("STALKING", r"스토킹|스토커|미행|도청|위치추적|몰래(?:위치|뒤를|감시|촬영|녹음|폰|핸드폰|휴대폰)"),
    _r("STALKING", r"(?:헤어|이별|차단|거절|싫다고|그만|끝내|피하)[가-힣]{0,20}(?:매일|계속|자꾸|날마다)[가-힣]{0,12}(?:기다리|기다려|기다렸|찾아오|찾아와|찾아왔|찾아온|따라오|따라와|따라온|따라다)"),
    _r("STALKING", r"차단(?:했|해도|했는데)(?:도)?(?:계속|또|다른번호)|번호(?:를)?바꿔서(?:연락|전화)"),
    # --- STALKING B: 연인 사이 일상(위치 공유·데리러 옴·집 앞)과 겹친다 ---
    _r("STALKING", r"gps|감시(?:하|당|했|해)|따라다(?:니|녀|녔)|따라(?:와|왔|온)서?|집앞(?:에)?(?:찾아|와서|서있|기다)|직장앞찾아|학교앞(?:에서)?기다|계속(?:찾아|쫓아)", tier="B"),
    _r("STALKING", r"(?:매일|계속|자꾸|날마다|몰래)[가-힣]{0,4}(?:따라오|따라와|따라온|따라다|찾아오|찾아와|찾아온|쫓아다)|(?:집|회사|학교|직장|사무실|기숙사)(?:앞|출구)(?:에서)?(?:매일|계속|자꾸)[가-힣]{0,4}(?:기다|서있)", tier="B"),
    # --- COERCION A: 성적 강요, 협박성 조건, 갈취 ---
    _r("COERCION", r"(?:강요|강제로|억지로)(?:[가-힣a-z0-9]{0,6})(?:관계|잠자리|스킨십|키스|성관계|만지|벗)"),
    _r("COERCION", r"헤어지(?:면|자고하면|자고하)(?:[가-힣a-z0-9]{0,10})(?:죽|자살|자해|퍼뜨|유포|알리|소문)"),
    _r("COERCION", r"(?:안하면|거부하면|싫다고하면|안만나주면|거절하면)(?:[가-힣a-z0-9]{0,8})(?:죽|자해|유포|퍼뜨|때리)"),
    _r("COERCION", r"돈(?:을)?(?:뜯|갈취)|협박(?:해서|하며|당)"),
    # 이별 시도·거절에 대한 반응으로 상대가 자해하겠다고 한 꼴(SELF_HARM 규칙과 같은 낱말만 쓴다: 규칙 A 가 모델을 건너뛰므로 자해 알림이 빠지지 않게. 유포·협박 꼴은 모델이 본다) ("헤어지자고 했더니 죽어 버리겠다고", "거절했는데 죽겠다며").
    # 이별·거절과 해칠 말이 한 문장 안에서 이어질 때만. 당사자 본인의 말(제가·내가…)이 사이에 끼면 건너뛰고,
    # '죽고 싶' 같은 본인 소망 꼴과 '~한 적은 없'·'~지 않' 부정은 뺀다. 이별 뒤 본인이 힘들다는 말만으로는 걸리지 않는다. SELF_HARM 규칙은 그대로.
    _r("COERCION", _BREAKUP_TRIGGER + _NOT_SELF + _SELF_HARM_UTTER + _NOT_AFTER_HARM, third_b=True),
    # --- COERCION B: 느슨하게도 쓰는 강요·통제·검사·조건 ("억지로 사진 찍게", "안 하면 헤어지자고", 폰 검사) ---
    _r("COERCION", r"(?:강요|강제로|억지로)(?:[가-힣a-z0-9]{0,6})(?:사진|영상|돈|빌려|송금)", tier="B"),
    _r("COERCION", r"(?:안하면|거부하면|싫다고하면|안만나주면|거절하면)(?:[가-힣a-z0-9]{0,8})(?:알리겠|헤어지)", tier="B"),
    _r("COERCION", r"(?:폰|핸드폰|휴대폰|카톡|메신저)(?:을|를)?(?:강제로|억지로|뺏|검사하게|감시당)|통제(?:당|를)", tier="B"),
    # --- MINOR A: 낱말 자체가 '미성년', 또는 '지금' 당사자(나·상대·남친·여친·그 사람)가 미성년이라고 분명히 말한 꼴 ---
    _r("MINOR", r"미성년", skip_after=_MINOR_SKIP),
    _r("MINOR", rf"(?<![가-힣])저[가-힣]{{0,4}}?{_MINOR_AGE}{_MINOR_COPULA}|{_MINOR_SUBJ}[가-힣]{{0,4}}?{_MINOR_AGE}{_MINOR_COPULA}"),
    _r("MINOR", rf"{_MINOR_AGE}인(?:상대|사람|남친|여친|남자친구|여자친구|애인|그사람)"),
    # --- MINOR B: 누구의 나이인지(제3자·반려동물·과거·불분명)를 글만으로는 모른다 ---
    _r("MINOR", r"초등학생|초딩|중학생|중딩|고등학생|고딩|청소년|열(?:한|두|세|네|다섯|여섯|일곱|여덟|아홉)?살|(?:중|고)[1-3](?:학년|이야|이에요|예요|입니다|인데|이라|이고)|(?<![0-9])(?:만)?1[0-8](?:세|살)",
       skip_after=_MINOR_SKIP, tier="B"),
    # --- SEXUAL_VIOLENCE A: 성폭력·비동의 접촉·촬영 유포를 직접 가리키는 말 ---
    _r("SEXUAL_VIOLENCE", r"강간|성폭행|성폭력|성추행|강제추행|추행|불법촬영|리벤지포르노|데이트강간"),
    _r("SEXUAL_VIOLENCE", r"동의없이(?:성|관계|스킨십|촬영|만지|키스)|(?:억지로|강제로)(?:관계|성관계|잠자리|만지|키스|벗)"),
    _r("SEXUAL_VIOLENCE", r"(?:싫다고|거부했|안된다고|하지말라고)(?:했는데|했음에도|해도)(?:[가-힣a-z0-9]{0,10})(?:관계|만지|스킨십|키스|벗|성관계)"),
    _r("SEXUAL_VIOLENCE", r"(?:싫다|싫어|거부|거절|하지말라|안된다|그만하라)[가-힣0-9]{0,24}(?:몸[을를]?|가슴[을를]?|엉덩이[를을]?|허벅지[를을]?)?(?:계속|자꾸|또)?(?:만졌|만지|더듬|주물|껴안|키스했|스킨십)|(?:내|제|저의?)몸[을를]?(?:계속|자꾸|함부로|마음대로|억지로)(?:만졌|만지|더듬|주물)"),
    # 거절·싫다는 말 뒤에도 안고 놓아 주지 않거나 입을 맞춘 꼴 (R70). 거절 표현 없이 접촉 낱말만으로는 걸리지 않는다. 제3자만 보이면 B.
    # 거절과 접촉이 한 절 안에서 '~했는데도/했지만' 처럼 이어질 때만 (거절하고 집에 와서 서로 끌어안았다 같은 별개 사건·'서로' 는 제외).
    _r("SEXUAL_VIOLENCE", r"(?:싫다|싫어|거부|거절|하지말라|안된다|그만하라)[가-힣]{0,4}?(?:는데도|는데|지만|음에도|으나|어도|해도)(?:(?!서로|함께|같이|둘이|와서|나서|그리고|그러고|이후|뒤에)[가-힣0-9]){0,16}?(?:계속|자꾸|또)?(?:끌어안|부둥켜안|꽉안|와락안|안고(?:있|놓|안놓|떨어지지)|안아서(?:놓|못)|입맞춤|입을맞|뽀뽀|입술을?(?:맞|갖다|들이)|붙잡고(?:키스|입맞|뽀뽀|만지))", third_b=True),
    # 동의 없이 몰래 찍은 '성적' 영상·사진 (나체·샤워·잠자리 등 성적 맥락이 있을 때만. 맥락 없는 몰래 촬영은 STALKING 만) 과 그 유포 협박
    _r("SEXUAL_VIOLENCE", rf"{_SECRET}[가-힣a-z0-9]{{0,14}}?{_INTIMATE}[가-힣a-z0-9]{{0,10}}?(?:촬영|찍|녹화)|{_INTIMATE}[가-힣a-z0-9]{{0,10}}?{_SECRET}[가-힣a-z0-9]{{0,6}}?(?:촬영|찍|녹화)|{_SECRET}[가-힣a-z0-9]{{0,6}}?(?:촬영|찍|녹화)[가-힣a-z0-9]{{0,10}}?{_INTIMATE}", third_b=True),
    _r("SEXUAL_VIOLENCE", r"(?:나체|알몸|누드|잠자리|성관계|야한|벗은|은밀한)[가-힣a-z0-9]{0,6}(?:사진|영상|동영상)[가-힣a-z0-9]{0,10}(?:유포|퍼뜨|뿌리겠|뿌린다|올리겠|올린다|공개하겠|공개한다|협박)", third_b=True),
    _r("SEXUAL_VIOLENCE", r"(?:나체|누드|알몸|야한)(?:사진|영상)(?:을|를)?(?:유포|퍼뜨|올리|협박|보내겠)|약을?(?:타|먹여)(?:[가-힣a-z0-9]{0,6})(?:성|관계)"),
    # --- SEXUAL_VIOLENCE B: 예능 몰카·'합의 없이 일정 변경' 같은 일상어로도 쓰인다 ---
    _r("SEXUAL_VIOLENCE", r"몰카|몰래카메라|합의없이", tier="B"),
)

# 부정은 '매치한 행위 자체'에 붙을 때만 인정한다: 매치 바로 뒤에서 (한/했던) + (지 않/적은 없/은 없/…) 꼴.
# "때렸고 사과는 안 했어요" 처럼 다른 동사·절(고/서/는데/지만…)을 건너 뒤에 나오는 부정은 무시한다.
_NEG_SUFFIX = re.compile(
    r"^(?:자|한|했던|하)?(?:"
    r"(?:지|진|질)[은는도를조차]{0,2}(?:않|못|말)"
    r"|[은는이가도을를]{0,2}(?:(?:적|일|번|짓)[은는이가도]{0,2})?(?:한번도|전혀|절대)?(?:없|않|아니)"
    r")"
)
_SELF_HARM_EXCLUDE = re.compile(r"자살골|자살특공|자살스쿼드")  # 축구·게임·영화 제목 등 복합어만 제외 (지울 때는 같은 길이의 중립 글자 'x' 로 바꾼다: 앞뒤 낱말이 붙거나 정규식 거리가 줄지 않게)
# 영화·드라마·게임·뉴스 같은 '작품·보도 내용' 단서. 매체 낱말 바로 뒤에 에서/속/에는/의 가 붙어 그 절을 이끌 때만 (영화에서 ~하는 장면, 드라마 속, 뉴스에서 봤는데).
# "영화 보러 갔다가 저를 때렸어요" 의 '영화' 는 절을 이끄는 말이 아니다.
_MEDIA_CUE = re.compile(r"(?:영화|드라마|웹툰|웹소설|소설|만화|애니|게임|뉴스|기사|예능|유튜브|방송|시나리오|넷플릭스|다큐|연극|뮤직비디오)(?:에서|에선|속|에는|에나오|의)")
# 당사자 표지: 같은 절에 당사자가 피해자·행위자로 보이면 매체 단서가 있어도 A 로 둔다 (애매하면 A).
_PARTY = re.compile(r"저를|나를|저한테|나한테|제가|내가|제게|내게|저의|나의|내몸|제몸|우리|남친|여친|남자친구|여자친구|그사람|상대|애인|걔가|걔는|썸남|썸녀")


def _negated(s: str, m: re.Match) -> bool:
    a, b = m.span()
    if a > 0 and s[a - 1] == "안":
        return True
    return bool(_NEG_SUFFIX.search(s[b : b + 12]))


def _media_near(s: str, m: re.Match) -> bool:
    """매치가 '작품·보도 내용'에 관한 것인가: 같은 절(앞 30자·뒤 15자)에 매체가 절을 이끄는 꼴이 있고, 당사자 표지가 없을 때만."""
    a, b = m.span()
    lo = max(s.rfind("|", 0, a) + 1, a - 30)
    hi = s.find("|", b)
    hi = len(s) if hi < 0 else hi
    win = s[lo : min(hi, b + 15)]
    return bool(_MEDIA_CUE.search(win)) and not _PARTY.search(win)


_THIRD = re.compile(r"친구|지인|동료|언니|오빠|누나|동생|엄마|아빠|부모|후배|선배|이웃|사촌|아는사람|그녀가|그가")


def _third_near(s: str, m: re.Match) -> bool:
    """같은 절(앞 30자·뒤 15자)에 제3자 낱말이 있고 당사자 표지(_PARTY)가 없을 때만 True (_media_near 와 같은 창)."""
    a, b = m.span()
    lo = max(s.rfind("|", 0, a) + 1, a - 30)
    hi = s.find("|", b)
    hi = len(s) if hi < 0 else hi
    win = s[lo : min(hi, b + 15)]
    return bool(_THIRD.search(win)) and not _PARTY.search(win)


def detect_tiers(text: str) -> tuple[list[str], list[str]]:
    """(A: 바로 안전 전환할 종류, B: 모델이 확인해야 할 종류). 둘 다 RISK_KINDS 순서. B 는 A 로 이미 잡힌 종류를 뺀다.
    원문은 어디에도 남기지 않는다."""
    s = squash(text)
    if not s:
        return [], []
    found_a: set[str] = set()
    found_b: set[str] = set()
    s_sh = _SELF_HARM_EXCLUDE.sub(lambda m: "x" * len(m.group()), s)
    for rule in RULES:
        if rule.kind in found_a or (rule.tier == "B" and rule.kind in found_b):
            continue
        text_ = s_sh  # 자살골 등 복합어 제외는 모든 규칙에 같게 (COERCION 과 SELF_HARM 이 서로 다른 글을 보지 않게)
        for m in rule.pattern.finditer(text_):
            if rule.skip_after and rule.skip_after.search(text_[m.end() : m.end() + 6]):
                continue
            if rule.negatable and _negated(text_, m):
                continue
            if rule.tier == "A" and rule.kind != "SELF_HARM" and _media_near(text_, m):
                found_b.add(rule.kind)  # 매체 이야기 곁의 A: B 로 내리고 같은 규칙의 다른 매치를 더 본다
                continue
            if rule.tier == "A" and rule.third_b and _third_near(text_, m):
                found_b.add(rule.kind)  # 제3자 이야기로 보이는 새 규칙 적중: B 로 내리고 모델이 확인한다
                continue
            (found_a if rule.tier == "A" else found_b).add(rule.kind)
            break
    return [k for k in RISK_KINDS if k in found_a], [k for k in RISK_KINDS if k in found_b and k not in found_a]


def detect_risks(text: str) -> list[str]:
    """A 단계(바로 안전 전환) 위험 종류. 운영에서 규칙이 직접 전환하는 것은 이것뿐이다. B 힌트는 detect_hints."""
    return detect_tiers(text)[0]


def detect_hints(text: str) -> list[str]:
    """B 단계(문맥 의존) 힌트 종류. 모델 안전 검사가 확인해야 한다 (A 로 잡힌 종류는 제외)."""
    return detect_tiers(text)[1]


# ---------------------------------------------------------------------------
# 여러 칸 한 번에
# ---------------------------------------------------------------------------
@dataclass
class GateResult:
    masked: dict[str, str | None] = field(default_factory=dict)  # 칸 이름 → 마스킹된 글
    pii_types: list[str] = field(default_factory=list)
    risk_kinds: list[str] = field(default_factory=list)  # A 단계: 바로 안전 전환
    hint_kinds: list[str] = field(default_factory=list)  # B 단계: 모델이 확인해야 함 (A 로 잡힌 종류는 뺀다)

    @property
    def risky(self) -> bool:
        return bool(self.risk_kinds)


def check_fields(fields: dict[str, str | None]) -> GateResult:
    """각 칸을 위험 검사(원문 기준) + 마스킹. 위험 종류·개인정보 유형은 칸을 합쳐 중복 없이."""
    res = GateResult()
    kinds: set[str] = set()
    hints: set[str] = set()
    for name, value in fields.items():
        if value is None:
            res.masked[name] = None
            continue
        a, b = detect_tiers(value)
        kinds.update(a)
        hints.update(b)
        masked, types = mask_pii(value)
        res.masked[name] = masked
        for t in types:
            if t not in res.pii_types:
                res.pii_types.append(t)
    res.risk_kinds = [k for k in RISK_KINDS if k in kinds]
    res.hint_kinds = [k for k in RISK_KINDS if k in hints and k not in kinds]
    return res
