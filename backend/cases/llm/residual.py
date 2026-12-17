"""잔존 식별자 탐지기 — mask_pii 와 독립된 두 번째 검사 (구현을 공유하지 않는다).

마스킹이 끝난 문자열에 '아직도' 강한 식별 신호가 남았는지만 본다. 걸리면 전송을 막는다 (LLMBlocked PII_REMAINING).
보수적으로, 일상 문장을 막는 오탐을 줄이는 쪽으로 만들었다 (날짜 '2024-12-11', '3년', '카톡 ok' 는 통과).

신호
  DIGITS    자리표시자 '[...]' 밖의 숫자 7자리 이상 연속, 또는 3-4-4 꼴로 구분된 번호
  AT        '@'
  URL       http / www. / .com .kr .net .co 등 도메인 꼴
  SNS_ID    카톡·인스타 등 + 영문·숫자 아이디 (숫자·_·. 가 있거나 6자 이상)
  NAME      (전송 경계는 막지 않고 [이름] 으로 바꾼다 — mask_names)  흔한 성(姓) + 한글 2자 + 사람 조사(가·는·한테·랑·에게…), 낱말 앞이 공백·문장 시작인 위치.
            '에/게/서/로/도' 로 끝나는 3음절(이번에는, 최근에는 …)은 제외한다. 이름 탐지는 어차피 불완전하다.
"""

from __future__ import annotations

import re

_PLACEHOLDER = re.compile(r"\[[^\]\n]{1,12}\]")
_DIGITS = re.compile(r"\d{7,}|(?<!\d)\d{2,4}[\s.-]\d{3,4}[\s.-]\d{4}(?!\d)")
_SPLIT = re.compile(r"(?<!\d)\d+(?:[^\w]{1,3}\d+)+(?!\d)")  # 기호·공백·이모지(최대 3자)로만 이어진 숫자 묶음
_URL = re.compile(r"https?|www(?![A-Za-z])|\.(?:com|kr|net|org|io|me|co)\b", re.I)
_SNS = re.compile(
    r"(?:kakao|insta|카톡|카카오|인스타|라인|텔레그램|디스코드|트위터|페북)\w{0,6}\s*(?:아이디|id|계정)?\s*[:=는은]?\s*([A-Za-z0-9._]{4,})",
    re.I,
)
_SURNAMES = (
    "김이박최정강조윤장임한오서신권황안송류전홍고문양손배백허유남심노하곽성차주우구민나진지엄채원천방공현함변염여추도소석선설마길연위표명기반왕금옥육인맹제모탁국어은편용예경봉사부"
)
_NAME = re.compile(
    rf"(?<![가-힣])(?P<word>[{_SURNAMES}][가-힣](?P<y>[가-힣]))(?:이가|이는|이한테|이랑|이에게|가|는|한테|랑|에게)(?![가-힣])"
)
_NOT_NAME_END = set("에게서로도은는의")
# 성 글자로 시작하는 흔한 3음절 낱말 (+ 조사). 이름으로 오탐하지 않는다. 이름 탐지는 어차피 불완전하다 — 이 목록은 자주 쓰는 말만 덮는다.
COMMON_WORDS = frozenset(
    "연락처 이야기 나머지 어머니 전화기 선생님 사장님 부모님 어머님 아버님 할머님 교수님 고객님 간호사 소개팅 주인공 "
    "연락 문자 정말 조금 진짜 이번 장소 시간 주소지 사진기 노래방 전화번호 문제점 마지막 우리집 한국어 영어 "
    "여자친구 남자친구 신경질 오해가 기분이 고민이 민감해 반응이 성격이 표정이 말투가 인정이 지금이 오늘이 어제가".split()
)


def _is_common(m: re.Match) -> bool:
    w = m.group("word")
    return w in COMMON_WORDS or w[:2] in COMMON_WORDS or m.group("y") in _NOT_NAME_END


def mask_names(text: str, placeholder: str = "[이름]") -> tuple[str, int]:
    """이름꼴(성+이름+조사)을 자리표시자로 바꾼다. 흔한 낱말은 건드리지 않는다. 조사까지 한 덩어리로 바뀐다 ('김민수가 늦었다' → '[이름] 늦었다')."""
    n = 0

    def sub(m: re.Match) -> str:
        nonlocal n
        if _is_common(m):
            return m.group(0)
        n += 1
        return placeholder

    return _NAME.sub(sub, text or ""), n


def signals(text: str) -> list[str]:
    s = _PLACEHOLDER.sub(" ", text or "")
    out: list[str] = []
    if _DIGITS.search(s) or any(len(re.sub(r"\D", "", m.group(0))) >= 9 for m in _SPLIT.finditer(s)):
        out.append("DIGITS")
    if "@" in s:
        out.append("AT")
    if _URL.search(s):
        out.append("URL")
    for m in _SNS.finditer(s):
        ident = m.group(1)
        if re.search(r"[\d_.]", ident) or len(ident) >= 6:
            out.append("SNS_ID")
            break
    for m in _NAME.finditer(s):
        if not _is_common(m):
            out.append("NAME")
            break
    return out


def strings_of(obj):
    """중첩 dict/list 안의 모든 문자열 (키는 제외)."""
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for v in obj.values():
            yield from strings_of(v)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            yield from strings_of(v)


def find_residual(obj) -> list[str]:
    found: list[str] = []
    for t in strings_of(obj):
        for k in signals(t):
            if k not in found:
                found.append(k)
    return found
