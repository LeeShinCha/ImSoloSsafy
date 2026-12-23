"""외부 AI 로 보내기 직전에만 흔한 이름을 가명 '〈렌〉' 으로 바꾸고, 답을 받자마자 되돌린다. 순수 함수 (Django·DB 에 기대지 않는다).

이름 찾기: 흔한 성(두 글자 성 포함) + 흔한 이름 사전(given_names.py). 뒤에 조사·어미·호칭이 붙었거나 아무것도 없을 때 찾고,
흔한 말과 꼴이 같은 것은 뺀다. 한계: 성 없는 이름, 띄어 쓴 이름, 외자·영문 이름, 사전에 없는 이름의 일부 꼴은 못 찾는다.
가명: '〈' + 한글 음절 + '〉'. 원래 이름과 길이가 같고, 가운데 음절의 받침을 이름 끝 글자에 맞춘다.
대응표(Aliases)는 시도 한 번 동안 메모리에만 있다. 저장·직렬화·로그에 넣지 않는다.
"""

from __future__ import annotations

import itertools
import re
import unicodedata

from cases.llm.gateway import LLMBlocked
from cases.llm.given_names import GIVEN_NAMES
from cases.llm.residual import _NAME, _NOT_NAME_END, _SURNAMES, COMMON_WORDS, _is_common, strings_of

# ---- 사전 이름 규칙 (성 + GIVEN_NAMES) ----
_COMPOUND_SURNAMES = "남궁|황보|제갈|선우|독고|사공|서문"
_JOSA = (
    "에게선|한테선|에게서|한테서|에서|한텐|였던|였어|였는데|였고|였지만|였지|이었던|이었는데|이었어|인지|라니|라면|이라면|더러|보고|"
    "이라고|이라는|이라서|이었다|이에요|께서|부터|까지|보다|처럼|하고|한테|에게|마저|조차|밖에|이나|이랑|이야|라고|라는|라서|"
    "였다|이다|예요|인데요|인데|네요|이네요|이었어요|였어요|이라며|라며|이라던|라던|이던데|던데|이고|이며|이란|만큼|따라|같이|끼리|대로|으로|이|은|는|가|와|과|를|을|도|의|만|야|아|랑|께|나|란|뿐|로|에|씨|님|군|양|네"
)
# 이름에 붙여 쓰는 말
_SUFFIX = (
    "입니다|이죠|죠|임|잖아요|잖아|거든요|거든|였습니다|이었습니다|라던데|때문에|때문|땜에|쪽|꺼|네집|랑은|"
    "오빠|언니|누나|형|동생|선배|후배|쌤|선생님|팀장|대리|과장|부장|사원"
)
_DICT = re.compile(
    rf"(?<![가-힣])(?P<word>(?:{_COMPOUND_SURNAMES}|[{_SURNAMES}라])(?P<given>{"|".join(sorted(GIVEN_NAMES))}))(?P<josa>(?:{_SUFFIX}|{_JOSA}){{0,4}})(?![가-힣])"
)
# '성 + 사전 이름' 과 꼴이 같은, 낱말 전체가 흔한 말이라 찾지 않는 것 (가·는·한테 등이 붙은 꼴은 residual 의 사람 조사 규칙이 본다)
_NOT_NAMES = frozenset(
    "이나라 하소연 이태리 기준서 표준서 공연서 사진서 구성원 국정원 고시원 국민주 인민주 서민주 반민주 안정화 인정화 공정화 진정인 함정원 "
    "표현주 소유주 현재성 현재인 부재인 사태인 우승기 나아진 모아진 모여진 인하율 여주연 남주연 여성미 남성미 구성미 지정석 고정석 "
    "백수인 한정식 고정식 방지용 유지용 금지용 소지용 지지용 표지용 편지용 공지용 반지용".split()
)
# 조사 없이 끝나면 일반 말로 보는 것 ('씨·님' 이 뒤따르거나 조사가 붙으면 이름). '~은' 은 명사 + 은, '~한' 은 용언, '~하나' 는 '편하나(만)' 꼴
_BARE_NOUNS = frozenset(
    "여성은 남성은 이성은 인성은 지성은 구성은 본성은 조성은 반성은 양성은 모성은 천성은 기성은 편성은 명성은 신성은 정성은 "
    "인정은 안정은 진정은 고정은 국정은 조정은 추정은 심정은 설정은 표정은 사정은 부정은 긍정은 여정은 선정은 지정은 공정은 예정은 "
    "우정은 모정은 함정은 보정은 배정은 방정은 원정은 주정은 정정은 한정은 "
    "반영은 공영은 국영은 방영은 안경은 변경은 배경은 신경은 구경은 전경은 서정은 우승은 연승은 전승은 반승은 "
    "마주한 편하나 원하나 변하나 선하나 전하나 구하나 심하나".split()
)
# '낱말 + 나' · '낱말 + 라' 꼴(여유나 · 정보라는): 조사가 아래일 때만 일반 말. '가·한테·랑·씨' 가 붙으면 이름이다
_OR_NOUNS = frozenset("여유나 공유나 소유나 권유나 우유나 자유나 이유나".split())
_COPULA_NOUNS = frozenset("정보라 홍보라 이유라 사유라 여유라 소유라 공유라 권유라 우유라".split())
_OR_TAILS = ("", "도")
_COPULA_TAILS = ("", "도", "죠", "잖아", "잖아요")  # '는' 은 넣지 않는다: '정보라는' 은 실제 이름의 주제 꼴과 같다
# 위 규칙으로 안 걸리는 '~서' 문서·장소 낱말
_SEO_WORDS = frozenset(
    "지원서 신청서 이력서 고지서 안내서 설명서 진술서 소개서 진단서 기획서 반성서 성명서 송장서 주문서 연설서 지시서 경위서 사유서 설문서 "
    "공문서 명세서 제안서 제출서 선언서 진정서 지침서 전문서 인문서 소견서 양식서 추천서 성적서 전부서 이순서 현장서 부산서 인천서".split()
)
# 사전 이름이 '하' 로 끝날 때 앞 두 글자가 용언 어간이면 '~하라고·~하네·~하에' 는 용언 (지시하라고 · 이동하라는)
_HA_STEMS = frozenset("고민 유지 이동 구성 표시 지시 제시 전시 주시 명시 예시 기준 변동 감동".split())

# '이유나' 는 흔한 실제 이름이라 '는·도' 는 앞에 이런 말이 있을 때만 '이유 + 나' 로 본다 (그 이유나 …)
_REASON_LEAD = ("그 ", "무슨 ", "어떤 ", "딱히 ", "별 ", "아무 ")

def _followed_by_honorific(m: re.Match) -> bool:
    return m.string[m.end() :].lstrip().startswith(("씨", "님"))


def _is_noun_suffix(m: re.Match, w: str, josa: str) -> bool:
    """'여유 + 나' · '정보 + 라는' 처럼 낱말 뒤에 말이 붙은 것인지."""
    if _followed_by_honorific(m):
        return False
    if w == "이유나" and josa:
        return josa in _OR_TAILS and m.string[: m.start()].endswith(_REASON_LEAD)
    return (w in _OR_NOUNS and josa in _OR_TAILS) or (w in _COPULA_NOUNS and josa in _COPULA_TAILS)


def _is_common_dict(m: re.Match) -> bool:
    """사전 이름 꼴인데 일반 말로 볼 것."""
    w, josa = m.group("word"), m.group("josa")
    if w in COMMON_WORDS or w in _NOT_NAMES or w in _SEO_WORDS:
        return True
    if _is_noun_suffix(m, w, josa):
        return True
    if not josa and w in _BARE_NOUNS:
        return not _followed_by_honorific(m)
    if m.group("given").endswith("하"):
        if josa == "나":
            return True  # '고민하나 …' 같은 용언
        if w[:2] in _HA_STEMS and josa.startswith(("라", "네", "에")):
            return True
    if josa == "는" and len(w) == 3 and w[2] not in _NOT_NAME_END:  # 용언 예외만 residual 의 사람 조사 규칙과 똑같이 (끝 글자 예외는 사전 이름에 안 쓴다)
        old = _NAME.match(m.string, m.start())
        if not old or w[:2] in COMMON_WORDS or not _is_common(old):  # 앞 두 글자 일치(장소·연락 …)는 사전 이름에 안 쓴다
            return False
        nxt = m.string[old.end() :].lstrip(" ").split(" ", 1)[0]  # 바로 뒤가 이름이거나 가려진 자리면 앞 낱말도 사람으로 본다
        return "[" not in nxt and all(_is_common_dict(a) for a in _DICT.finditer(nxt))
    return False


# ---- AI 가 지어 쓴 말 가려내기 (DEFERRED #55) ----
# 사용자 글에 이 약어만 있으면 로마자 이름으로 보지 않는다
_ABBREVIATIONS = frozenset("sns dm pc ok tv pt mt ot cctv mbti ktx srt atm vip pdf app lol ott".split())
_LATIN_WORD = re.compile(r"[A-Za-z]{2,}")
_HANGUL_RUN = re.compile(r"[가-힣]+")
# 낱자 뭉치: 낱자 사이에 글자·숫자가 아닌 문자가 몇 개든 끼어도 하나로 본다 ('ㅂ / ㅏ ~ ㄷ')
_JAMO_RUN = re.compile(r"[ㄱ-ㆎ](?:[\W_]*[ㄱ-ㆎ])*")
_JAMO = re.compile(r"[ㄱ-ㆎ]")
_OTHER_JAMO = re.compile(r"[\u1100-\u11ff\ua960-\ua97f\ud7b0-\ud7ff\uffa0-\uffdc]")  # NFC 뒤에도 남은 조합용 자모, 반각 자모
_CONSONANTS, _VOWELS = re.compile(r"[ㄱ-ㅎㅥ-ㆆ]+"), re.compile(r"[ㅏ-ㅣㆇ-ㆎ]+")
_BATCHIM_APART = re.compile(r"[가-힣](?![ㅋㅎ]+[가-힣])[ㄱ-ㅎ]+[가-힣]")  # '다ㄴ비'. 웃음 '늦어ㅋㅋ그래서' 는 뺀다


def _is_laugh(letters: str) -> bool:
    """웃음·울음 글자가 저마다 두 번 이상씩 이어진 것('ㅋㅋㅠㅠ'). 정규식으로 쓰면 반복이 겹쳐 짧은 글에서도 몇 초씩 걸린다."""
    return all(ch in "ㅋㅎㅠㅜㅡ" and len(list(same)) > 1 for ch, same in itertools.groupby(letters))


def _may_spell_in_jamo(text: str) -> bool:
    """풀어 쓴 이름일 수 있는 낱자가 있나. 자음만('ㅇㅋ')·모음만('ㅡㅡ')·웃음과 울음이 이어진 것('ㅋㅋㅠㅠ')은 아니다."""
    if _OTHER_JAMO.search(text) or _BATCHIM_APART.search(text):
        return True
    for run in _JAMO_RUN.findall(text):
        letters = "".join(_JAMO.findall(run))
        if not (_CONSONANTS.fullmatch(letters) or _VOWELS.fullmatch(letters) or _is_laugh(letters)):
            return True
    return False


def _may_hold_other_script_name(text: str) -> bool:
    """AI 가 한글로 옮겨 쓸 수 있는 글자(약어가 아닌 로마자 낱말, 한자·가나 등)가 있는지. 한글 낱자(ㅋㅋ·ㅠㅠ)는 괜찮다."""
    if any(w.lower() not in _ABBREVIATIONS for w in _LATIN_WORD.findall(text)):
        return True
    return any(c.isalpha() and not c.isascii() and "HANGUL" not in unicodedata.name(c, "") for c in text)


def model_words(user_texts: list[str]):
    """residual 의 keep 함수: 사용자가 쓴 글로는 알 수 없는 '성+2자+는/가' 는 AI 가 지어 쓴 말로 보고 가리지 않는다. 예외를 못 쓰는 사연은 None.
    AI 가 성과 이름을 합쳐 쓸 수 있어, 낱말 전체뿐 아니라 뒤 2자가 사용자 글의 어떤 한글 낱말 첫머리에도 없어야 한다.
    줄여 쓴 '김소란데요'(김소라 + ㄴ데요)도 '김소라' 로 보도록 초성·중성·종성으로 풀어(NFD) 견준다: 끝에 받침이 더 붙은 것까지 같은 말이다.
    한계: '남친태쿵이가' 처럼 앞말에 붙여 쓴 사전 밖 이름, 모음을 바꿔 쓴 이름('소랴')은 못 본다. 사용자 글로 정규식을 만들지 않는다."""
    joined: list[str] = []
    starts = [""]  # 낱말 첫머리부터 한글이 아닌 글자를 건너뛰며 읽은 2자
    for text in user_texts:
        text = unicodedata.normalize("NFC", text)
        if _may_hold_other_script_name(text) or _may_spell_in_jamo(text):
            return None
        runs = _HANGUL_RUN.findall(text)
        hangul, at = "".join(runs), 0
        for run in runs:
            starts.append(hangul[at : at + 2])
            at += len(run)
        joined.append(hangul)
    whole, heads = (unicodedata.normalize("NFD", "\n".join(x)) for x in (joined, starts))

    def keep(m: re.Match) -> bool:
        word = m.group("word")
        given = word[1:]
        spelled = unicodedata.normalize("NFD", word)
        return (
            m.group(0)[len(word) :] in ("는", "가")
            and given not in GIVEN_NAMES
            and "\n" + unicodedata.normalize("NFD", given) not in heads
            and spelled not in whole
        )

    return keep


def find_names(text: str) -> list[str]:
    """글에서 찾은 이름(성 + 이름, 조사 제외). 나온 순서, 중복 없음."""
    return list(dict.fromkeys(m.group("word") for m in _DICT.finditer(text or "") if not _is_common_dict(m)))


# ---------------------------------------------------------------- 가명
# 받침 없음 / ㄹ 받침 / 그 밖의 받침
_POOLS = (
    "게데레메베세제체케테페헤고도로모보소조초코토포호",
    "겔델렐멜벨셀젤첼켈텔펠헬골돌롤몰볼솔졸촐콜톨폴홀",
    "겐덴렌멘벤센젠첸켄텐펜헨곤돈론몬본손존촌콘톤폰혼",
)
_ANY_SYLLABLE = "".join(map(chr, range(ord("가"), ord("힣") + 1)))
_ALIAS_SHAPE = re.compile(r"〈([가-힣]{1,2})〉")
_BLANK_NAME = "아무개"
# 받침 있는 이름을 '아무개' 로 바꿀 때 뒤 조사 (조사 뒤가 한글이 아닐 때만)
_JOSA_AFTER_BLANK = {
    "이한테": "한테", "이에게": "에게", "이가": "가", "이는": "는", "이랑": "랑", "으로": "로", "이": "가", "은": "는", "을": "를", "과": "와", "아": "야",
}
_JOSA_AT = re.compile(rf"(?:{'|'.join(_JOSA_AFTER_BLANK)})(?![가-힣])")
_BRACKETED = re.compile(r"〈[^〈〉]{1,12}〉")


def _jong(ch: str) -> int:
    """_POOLS 번호: 0 받침 없음, 1 ㄹ 받침, 2 그 밖."""
    code = (ord(ch) - ord("가")) % 28
    return 0 if code == 0 else 1 if code == 8 else 2


def _candidates(kind: int, size: int):
    """가운데 음절 후보: 받침에 맞는 목록 → 다른 받침 목록 → 한글 음절 전체."""
    others = "".join(p for i, p in enumerate(_POOLS) if i != kind)
    for pool in (_POOLS[kind], others, _ANY_SYLLABLE):
        for chars in itertools.product(pool, repeat=size):
            yield "".join(chars)


# 이름·가명이 든 정규식은 만들지 않는다 (re 의 전역 캐시에 대응표가 남는다). 이름과 가명은 3 또는 4 글자라 dict 조회로 훑는다
_LENGTHS = (4, 3)  # 긴 것부터


def _find(text: str, table: dict, start: int = 0) -> tuple[int, str] | None:
    """start 부터 왼쪽에서 처음 나오는 table 의 키 (같은 자리면 긴 것)."""
    for i in range(start, len(text) - 2):
        for size in _LENGTHS:
            key = text[i : i + size]
            if key in table:
                return i, key
    return None


def _swap(text: str, table: dict, replace=None) -> str:
    """table 의 키를 왼쪽부터 값으로 바꾼다. replace(key, 키 뒤 위치) -> (바꿀 글, 이어서 볼 위치) 를 주면 그것을 쓴다."""
    parts, last = [], 0
    while hit := _find(text, table, last):
        i, key = hit
        end = i + len(key)
        new, after = replace(key, end) if replace else (table[key], end)
        parts += [text[last:i], new]
        last = after
    return "".join(parts) + text[last:]


def _map_strings(obj, fn):
    if isinstance(obj, str):
        return fn(obj)
    if isinstance(obj, dict):
        return {k: _map_strings(v, fn) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_map_strings(v, fn) for v in obj]
    return obj


class Aliases:
    """이름 ↔ 가명 대응표. 시도마다 새로 만든다. repr 은 개수만 내고 직렬화되지 않는다."""

    __slots__ = ("_alias", "_name")

    def __init__(self, names: list[str], haystack: str):
        """names: 처음 나온 순서. haystack: 원문 전체 — 여기 이미 있는 가명 후보는 쓰지 않는다. 후보가 없으면 LLMBlocked(PII_REMAINING)."""
        used = set(_ALIAS_SHAPE.findall(haystack))
        queues: dict[tuple[int, int], object] = {}
        self._alias: dict[str, str] = {}
        for name in names:
            key = (_jong(name[-1]), len(name) - 2)
            if key not in queues:
                queues[key] = _candidates(*key)
            middle = next((c for c in queues[key] if c not in used), None)
            if middle is None:
                raise LLMBlocked("PII_REMAINING")
            used.add(middle)
            self._alias[name] = f"〈{middle}〉"
        self._name = {v: k for k, v in self._alias.items()}

    def __repr__(self) -> str:
        return f"Aliases(n={len(self._alias)})"

    def __reduce__(self):
        raise TypeError("Aliases 는 직렬화하지 않는다")

    def hide(self, obj):
        """찾은 이름의 모든 출현(앞뒤 글자와 무관)을 가명으로 바꾼 사본."""
        return _map_strings(obj, lambda s: _swap(s, self._alias))

    def reveal(self, obj):
        """배정한 가명과 정확히 같은 글자만 이름으로 되돌린 사본."""
        return _map_strings(obj, lambda s: _swap(s, self._name))

    def tighten(self, obj):
        """복사 검사 전용: 배정한 가명 안에 공백만 넣은 꼴('〈 렌〉')을 붙인 사본. reveal 에는 쓰지 않는다."""

        def join(m: re.Match) -> str:
            joined = "".join(m.group(0).split())
            return joined if joined in self._name else m.group(0)

        return _map_strings(obj, lambda s: _BRACKETED.sub(join, s))

    def leaks(self, obj) -> bool:
        """obj 의 문자열에 실명이 남아 있는지."""
        return any(_find(t, self._alias) for t in strings_of(obj))

    def anonymize(self, text: str) -> tuple[str, int]:
        """실명과 가명을 모두 '아무개' 로 바꾼 글과, 들어 있던 서로 다른 이름의 수."""
        seen: set[str] = set()

        either = {**{n: n for n in self._alias}, **self._name}  # 실명·가명 → 실명

        def blank(key: str, end: int) -> tuple[str, int]:
            name = either[key]
            seen.add(name)
            m = _JOSA_AT.match(text, end)
            if not m:
                return _BLANK_NAME, end
            return _BLANK_NAME + (_JOSA_AFTER_BLANK[m.group(0)] if _jong(name[-1]) else m.group(0)), m.end()

        return _swap(text, either, blank), len(seen)


def build(payload, sources: list[str]) -> Aliases | None:
    """payload(dict·list)의 문자열과 sources 에서 이름을 찾아 대응표를 만든다. 이름이 없으면 None."""
    texts = [*strings_of(payload), *sources]
    names = list(dict.fromkeys(n for t in texts for n in find_names(t)))
    return Aliases(names, "\n".join(texts)) if names else None
