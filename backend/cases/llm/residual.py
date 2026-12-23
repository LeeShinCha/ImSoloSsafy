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
    "기대치 선택지 서비스 마무리 "
    "여자친구 남자친구 신경질 오해가 기분이 고민이 민감해 반응이 성격이 표정이 말투가 인정이 지금이 오늘이 어제가".split()
)


# '~하는/~히는/~해는' 꼴 용언·부사: 성 글자로 시작하는 2음절 낱말 + 하/히/해 (사랑하는·전화하는·정확히는 …) 는 이름꼴(성+이름 2자+조사)로 오탐되던 대표 패턴.
# 낱말 자체를 적는다 (앞 두 글자 접두 일치가 아니라 '낱말 + 하/히/해' 일치). 실제 이름과 겹치기 쉬운 낱말(고민·유지·이유 같은 이름 글자 조합)은 일부러 뺀다 — 이름 마스킹을 약화하지 않는다.
_HADA_STEMS = frozenset(
    "전화 반복 강요 방해 사과 인정 주장 위협 표현 선택 사랑 제안 오해 신뢰 기대 노력 고백 연락 신경 정확 조용 서서 소홀 신중 은근 강조 "
    "조심 주의 정리 고려 인식 연습 신고 설명 설득 소통 소개 전달 정직 조정 조절 조언 존중 지시 지적 집착 차별 참견 참고 추궁 추천 추측 "
    "통제 통화 판단 포기 폭로 한탄 합의 해명 해결 허락 허용 협박 협의 호소 화해 확인 환영 후회 흥분 간섭 감사 강제 거절 거부 걱정 결정 경고 경계 "
    "공유 관찰 구속 금지 기억 대화 대답 도발 동의 동정 만족 무시 문의 반박 반응 방치 배려 배신 변명 보고 복수 부탁 분노 비교 비난 사용 상담 "
    "선호 설정 소리 속상 수용 심각 안심 암시 약속 양보 억울 연애 예상 외면 용서 우려 위로 의존 의심 이별 입장 자랑 자책 작성 재촉 저장 적응 "
    "전환 전송 제외 제한 제공 제시 조사 주목 중단 증명 진행 진심 질투 차단 참여 책임 처리 청구 체크 초대 취소 치료 포함 표시 해석 행동 "
    "협조 호응 확신 활용 회피 훼손 이해 구분 공개 방어".split()
)
_HADA_ENDS = set("하히해")
# 이름 글자 조합과 겹치는 몇몇 예외 낱말(고민하·유지하·이유하 …)은 위 목록에 넣지 않았다. 그 밖의 3음절 용언 어간+는(소리치는·기억나는·오히려는 …)은 낱말 그대로 적는다.
_EXACT_COMMON_WORDS = frozenset(
    "오히려 기억나 소리치 신경쓰 서운해 서운하 한심해 기다리 함께하 마주치 어울리 부딪히 어긋나 나타나 "
    "나누자 나누려 나누기 고르자 나간다 모른다 원한다 여긴다 남긴다 전까지".split()
)


_PREDICATE_END = set("다요까죠네")
_NAME_FINALS = {0, 1, 4, 8, 16, 21}  # 이름 글자에 흔한 받침의 번호: 없음·ㄱ·ㄴ·ㄹ·ㅁ·ㅇ


def _verb_context(m: re.Match) -> bool:
    """용언 어간 + '는' 꼴인지: 조사가 정확히 '는' 이고, 바로 뒤 낱말이 서술어(…다/요/까/죠/네)로 끝나지 않을 때만 용언으로 본다.
    '가·이가·한테·랑·에게' 처럼 이름 조사가 붙은 꼴과, '~하는' 뒤에 서술어가 바로 오는 꼴('조정하는 늦었다')은 이름으로 보호한다 (모호하면 이름)."""
    if m.group(0)[len(m.group("word")):] != "는":
        return False
    if m.group("y") != "하" or m.group("word") in _EXACT_COMMON_WORDS:
        return True  # 부사·활용꼴(정확히는·오히려는·서운해는 …)은 이름 글자로 쓰이지 않는다
    nxt = m.string[m.end():].lstrip(" ").split(" ", 1)[0].rstrip(".,!?~…")
    return not (nxt and nxt[-1] in _PREDICATE_END)


def _cannot_be_name(m: re.Match) -> bool:
    """글자 꼴만으로 이름이 아닌 말. AI 가 지어 쓴 '반복되는·주고받는·어렵다는·이어지는·하는지는' 이 [이름] 으로 바뀌던 문제 (DEFERRED #55).
    누가 썼는지·사용자 글에 있는지는 보지 않는다. 이름일 수 있는 꼴은 넣지 않는다: 조율하는(율하), 부담하는(담하), 정해두는(해두), 소라와는·민지라는(이름 + 조사)."""
    w = m.group("word")
    mid, last, josa = w[1], w[2], m.group(0)[len(w) :]
    if last == "지" and mid in "는던떤할갈눌될볼킬":  # 하는지는 · 정할지가
        return josa in ("는", "가")
    if josa != "는":
        return False
    return (
        last in "되받"
        or (last == "다" and (ord(mid) - 0xAC00) % 28 not in _NAME_FINALS)  # 전했다는 · 어렵다는 · 소용없다는
        or (last in "지보가오두" and mid in "어겨켜쳐춰워눠쭤")  # 이어지는 · 지켜보는
    )


def _is_common(m: re.Match) -> bool:
    w = m.group("word")
    if w in COMMON_WORDS or w[:2] in COMMON_WORDS or m.group("y") in _NOT_NAME_END or _cannot_be_name(m):
        return True
    if w in _EXACT_COMMON_WORDS or (w[:2] in _HADA_STEMS and m.group("y") in _HADA_ENDS):
        return _verb_context(m)
    return False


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
    for m in _NAME.finditer(text or ""):  # mask_names 가 본 글 그대로 본다: 자리표시자를 지우면 뒤 낱말이 달라져 '이해하는 [이름] 고마워요' 의 '이해하' 가 이름으로 보인다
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
