"""콘텐츠 사전 검증 (C-06): 1차 규칙 + 분류기 → 정책 결정 → moderation_result 기록.

이 파일은 규칙과 결정만 다룬다(DB 접근 없음). 저장은 services.ModerationService가 한다.
결과에는 규칙 코드와 개수만 남기고, 걸린 단어나 원문 조각은 남기지 않는다.
"""

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Protocol

ALLOW, SUGGEST_EDIT, REVIEW, BLOCK = "ALLOW", "SUGGEST_EDIT", "REVIEW", "BLOCK"
_ORDER = [ALLOW, SUGGEST_EDIT, REVIEW, BLOCK]
# 따옴표로 남의 말을 옮긴 경우 한 단계씩 낮춘다. BLOCK은 운영자 확인(REVIEW)으로 남긴다
_QUOTED = {BLOCK: REVIEW, REVIEW: ALLOW, SUGGEST_EDIT: ALLOW, ALLOW: ALLOW}

# (사유 코드, 결정, 단어). 운영 중 늘리는 단어는 banned_word 표에 넣는다
LEXICON: list[tuple[str, str, tuple[str, ...]]] = [
    ("ABUSE", BLOCK, ("시발", "씨발", "씨팔", "병신", "개새끼", "좆같", "미친놈", "미친년")),
    # 철자를 바꿔 쓴 욕설 (자모 분리·숫자 끼우기·영타는 fold·_recompose·_dubeol이 따로 잡는다)
    ("ABUSE", BLOCK, ("씌발", "씨빨", "시빨", "쉬발", "c발", "씹새", "씹년", "씹할", "씹창", "좆", "썅년", "썅놈")),
    ("ABUSE", BLOCK, ("개새기", "개색기", "개색히", "개새키", "개쌔끼", "븅신", "등신새끼")),
    ("ABUSE", BLOCK, ("느금마", "니미럴", "엠창")),
    ("ABUSE", BLOCK, ("sibal", "ssibal", "shibal", "byungsin", "byeongsin")),
    ("ABUSE", SUGGEST_EDIT, ("지랄", "닥쳐", "ㅅㅂ", "ㅂㅅ", "ㅈㄹ", "ㅆㅂ", "ㅄ", "ㅅㄲ", "썅", "꺼져")),
    ("THREAT", BLOCK, ("죽여버릴", "죽여버린다", "죽여버리겠", "죽일거야")),
    ("HATE", BLOCK, ("김치녀", "한남충", "맘충", "틀딱충")),
    ("SEXUAL", BLOCK, ("섹파", "조건만남")),
    ("SELF_HARM_RISK", REVIEW, ("죽고싶다", "죽고싶어", "죽고싶은", "죽고싶네", "자살하고싶", "자해하고싶")),
]
# 금칙어와 글자가 겹치는 정상 낱말
BENIGN = ("시발점", "시발역", "시발택시")

CONTACT = [
    re.compile(r"01[016789][\s.\-]?\d{3,4}[\s.\-]?\d{4}"),
    re.compile(r"[\w.+\-]+@[\w\-]+\.[a-z]{2,}"),
    re.compile(r"https?://|www\.|open\.kakao|\b[\w\-]+\.(?:com|net|kr|me|gg)/", re.ASCII),
]
# 숫자를 낱말 경계로 보는 fold로는 못 잡는 숫자 욕설 ("18놈"). (사유 코드, 결정, 패턴)
PATTERNS: list[tuple[str, str, re.Pattern[str]]] = [
    ("ABUSE", BLOCK, re.compile(r"(?<!\d)1\s*8\s*(?:놈|년|새끼|새기|색기)")),
]
# 한글로 읽은 숫자 ("공일공 일이삼사…")와 숫자처럼 쓴 글자를 숫자로 바꿔 전화번호를 찾는다
_DIGIT_WORDS = str.maketrans("공영빵일이삼사오육칠팔구oO", "000123456789" + "00")
_PHONE = re.compile(r"(?<!\d)01[016789][\s.\-]*\d{3,4}[\s.\-]*\d{4}(?!\d)")
# 메신저·SNS 아이디나 오픈채팅으로 밖에서 만나자고 하는 경우
MESSENGER = re.compile(
    r"(?<![가-힣a-z])(?:카톡|카카오톡|katalk|kakao|텔레그램|텔레|telegram|디스코드|디코|discord|라인|line|위챗|wechat|"
    r"인스타|insta(?:gram)?|dm)\s*(?:아이디|id)?\s*[:：]?\s*@?[a-z0-9._#\-]{3,}"
    r"|오픈\s*(?:채팅|채팅방|톡|카톡)|오카방|갠톡\s*(?:주세요|줘|해요|ㄱ)",
    re.IGNORECASE,
)
# 은행 이름이나 "계좌" 바로 뒤의 숫자 묶음 (10자리 이상): 송금 유도·사기
_BANKS = (
    "계좌|국민|신한|우리|하나|농협|기업|카카오뱅크|카뱅|토스뱅크|토스|케이뱅크|새마을|우체국|수협|씨티|sc제일|"
    "부산|대구|경남|광주|전북|제주|신협|산업"
)
BANK_ACCOUNT = re.compile(rf"(?:{_BANKS})(?:은행)?\s*(?:계좌)?\s*[:：]?\s*((?:\d[\s\-]?){{10,16}})", re.IGNORECASE)


def contact_kinds(text: str) -> set[str]:
    """밖으로 연락·송금을 유도하는 정보의 종류: PHONE, EMAIL, URL, MESSENGER, BANK_ACCOUNT. 원문은 돌려주지 않는다."""
    plain = unicodedata.normalize("NFKC", text).lower()
    kinds = set()
    if CONTACT[0].search(plain) or _PHONE.search(plain.translate(_DIGIT_WORDS)):
        kinds.add("PHONE")
    if CONTACT[1].search(plain):
        kinds.add("EMAIL")
    if CONTACT[2].search(plain):
        kinds.add("URL")
    if MESSENGER.search(plain):
        kinds.add("MESSENGER")
    if any(len(re.sub(r"\D", "", m.group(1))) >= 10 for m in BANK_ACCOUNT.finditer(plain)):
        kinds.add("BANK_ACCOUNT")
    return kinds


REPEAT = re.compile(r"(\S)\1{14,}|(\S{2,10})(?:\s*\2){5,}")
QUOTES = re.compile(r"\"[^\"]{1,200}\"|“[^”]{1,200}”|‘[^’]{1,200}’|'[^']{1,200}'")

_HARD = set(".,!?;:\"'“”‘’()[]…/")  # 문장부호는 띄어쓰기처럼 낱말 경계로 본다


class ToxicityClassifier(Protocol):
    """한국어 다중 레이블 분류기 인터페이스. 점수는 0~1, 사용자에게 공개하지 않는다."""

    name: str
    version: str

    def predict(self, text: str) -> dict[str, float]: ...


@dataclass
class Verdict:
    decision: str = ALLOW
    rule_hits: list[dict[str, object]] = field(default_factory=list)
    labels: dict[str, float] = field(default_factory=dict)

    @property
    def reason_codes(self) -> list[str]:
        return sorted({str(h["code"]) for h in self.rule_hits})


def stricter(a: str, b: str) -> str:
    return max(a, b, key=_ORDER.index)


@dataclass
class _Folded:
    """비교용으로 접은 글자들. gap[i]는 i번째 글자 앞에 있던 것: 0 없음, 1 숫자(끼워 넣기), 2 띄어쓰기·문장부호."""

    text: str
    gap: list[int]


def fold(text: str) -> _Folded:
    chars: list[str] = []
    gaps: list[int] = []
    pending = 0
    for ch in unicodedata.normalize("NFKC", text).lower():
        if ch.isspace() or ch in _HARD:
            pending = 2
        elif ch.isdigit():
            pending = max(pending, 1)
        elif not ch.isalpha():
            continue  # 기호·이모지·보이지 않는 글자는 없는 것으로 본다 ("시@발")
        else:
            chars.append(ch)
            gaps.append(pending)
            pending = 0
    return _Folded("".join(chars), gaps)


def _recompose(text: str) -> str:
    """풀어 쓴 'ㅅㅣㅂㅏㄹ'을 '시발'로 모은다. NFKC가 받침 자리의 자음을 초성으로 남기는 것을 고친다."""
    decomposed = unicodedata.normalize("NFD", unicodedata.normalize("NFKC", text))
    final = {chr(0x1100 + c): chr(j) for c, j in _CHO_TO_JONG.items()}
    out = []
    for i, ch in enumerate(decomposed):
        prev = decomposed[i - 1] if i else ""
        nxt = decomposed[i + 1] if i + 1 < len(decomposed) else ""
        if ch in final and "ᅡ" <= prev <= "ᅵ" and not "ᅡ" <= nxt <= "ᅵ":
            ch = final[ch]
        out.append(ch)
    return unicodedata.normalize("NFC", "".join(out))


# 초성 순번 → 종성 코드 (ㄸ·ㅃ·ㅉ은 받침이 없다)
_CHO_TO_JONG = {
    0: 0x11A8, 1: 0x11A9, 2: 0x11AB, 3: 0x11AE, 5: 0x11AF, 6: 0x11B7, 7: 0x11B8, 9: 0x11BA, 10: 0x11BB,
    11: 0x11BC, 12: 0x11BD, 14: 0x11BE, 15: 0x11BF, 16: 0x11C0, 17: 0x11C1, 18: 0x11C2,
}  # fmt: skip


# 한글 자판으로 칠 것을 영문 상태로 친 글자 ("tlqkf" = 시발). 대문자는 쌍자음·ㅒ·ㅖ만 다르다
_KEYS = dict(zip("qwertyuiopasdfghjklzxcvbnm", "ㅂㅈㄷㄱㅅㅛㅕㅑㅐㅔㅁㄴㅇㄹㅎㅗㅓㅏㅣㅋㅌㅊㅍㅠㅜㅡ", strict=True))
_KEYS.update(dict(zip("QWERTOP", "ㅃㅉㄸㄲㅆㅒㅖ", strict=True)))
_CHO = "ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ"
_JUNG = "ㅏㅐㅑㅒㅓㅔㅕㅖㅗㅘㅙㅚㅛㅜㅝㅞㅟㅠㅡㅢㅣ"
_JONG = ["", *"ㄱㄲㄳㄴㄵㄶㄷㄹㄺㄻㄼㄽㄾㄿㅀㅁㅂㅄㅅㅆㅇㅈㅊㅋㅌㅍㅎ"]
_JUNG_PAIR = {"ㅗㅏ": "ㅘ", "ㅗㅐ": "ㅙ", "ㅗㅣ": "ㅚ", "ㅜㅓ": "ㅝ", "ㅜㅔ": "ㅞ", "ㅜㅣ": "ㅟ", "ㅡㅣ": "ㅢ"}
_JONG_PAIR = {
    "ㄱㅅ": "ㄳ", "ㄴㅈ": "ㄵ", "ㄴㅎ": "ㄶ", "ㄹㄱ": "ㄺ", "ㄹㅁ": "ㄻ", "ㄹㅂ": "ㄼ", "ㄹㅅ": "ㄽ",
    "ㄹㅌ": "ㄾ", "ㄹㅍ": "ㄿ", "ㄹㅎ": "ㅀ", "ㅂㅅ": "ㅄ",
}  # fmt: skip
_LATIN_RUN = re.compile(r"[A-Za-z]{3,}")


def _compose(jamo: str) -> str:
    """두벌식 자모열을 음절로 모은다 (자판 입력기와 같은 규칙: 모음 앞의 자음은 다음 글자의 초성)."""
    out, i, n = [], 0, len(jamo)

    def vowel(k: int) -> bool:
        return k < n and jamo[k] in _JUNG

    while i < n:
        c = jamo[i]
        if c not in _CHO or not vowel(i + 1):
            out.append(c)
            i += 1
            continue
        v, i = jamo[i + 1], i + 2
        if i < n and v + jamo[i] in _JUNG_PAIR:
            v, i = _JUNG_PAIR[v + jamo[i]], i + 1
        jong = ""
        if i < n and jamo[i] in _JONG and not vowel(i + 1):
            jong, i = jamo[i], i + 1
            if i < n and jong + jamo[i] in _JONG_PAIR and not vowel(i + 1):
                jong, i = _JONG_PAIR[jong + jamo[i]], i + 1
        out.append(chr(0xAC00 + (_CHO.index(c) * 21 + _JUNG.index(v)) * 28 + _JONG.index(jong)))
    return "".join(out)


def _dubeol(text: str) -> str:
    """영문 상태로 친 한글을 되돌린다. 세 글자 이상 이어진 로마자만 바꾼다 (비교용 사본에만 쓴다)."""

    def convert(m: re.Match[str]) -> str:
        return _compose("".join(_KEYS.get(ch, _KEYS.get(ch.lower(), ch)) for ch in m.group()))

    return _LATIN_RUN.sub(convert, text)


def _variants(text: str) -> list[_Folded]:
    return [fold(text), fold(_recompose(text)), fold(_dubeol(text))]


def _matches(folded: _Folded, word: str) -> bool:
    """낱말 안에서 이어지면 바로 일치. 경계를 건너면 "다시 발표"처럼 우연히 이어진 경우를 거른다."""
    start = folded.text.find(word)
    while start >= 0:
        end = start + len(word)
        inner = max(folded.gap[start + 1 : end], default=0)
        at_start = start == 0 or folded.gap[start] > 0
        at_end = end == len(folded.text) or folded.gap[end] > 0
        if inner == 0:
            ok = not _benign(folded.text, start, end)
        elif inner == 1 or len(word) >= 4:
            ok = at_start
        else:
            ok = at_start and at_end
        if ok:
            return True
        start = folded.text.find(word, start + 1)
    return False


def _benign(text: str, start: int, end: int) -> bool:
    for word in BENIGN:
        at = text.find(word, max(0, end - len(word)), start + len(word))
        if at != -1 and at <= start and end <= at + len(word):
            return True
    return False


def contains(text: str, word: str) -> bool:
    """우회 문자(띄어쓰기·기호·전각·숫자·자모 분리)를 걷어 내고 낱말이 들어 있는지 본다."""
    w = fold(word).text
    return bool(w) and any(_matches(v, w) for v in _variants(text))


def _scan(text: str, banned: Iterable[tuple[str, str]]) -> list[tuple[str, str]]:
    variants = _variants(text)
    entries = [(code, decision, w) for code, decision, words in LEXICON for w in words]
    entries += [("BANNED_WORD", SUGGEST_EDIT if sev == "SUGGEST" else BLOCK, w) for w, sev in banned]
    hits = []
    for code, decision, raw in entries:
        word = fold(raw).text
        if word and any(_matches(v, word) for v in variants):
            hits.append((code, decision))
    plain = unicodedata.normalize("NFKC", text)
    hits += [(code, decision) for code, decision, rx in PATTERNS if rx.search(plain)]
    return hits


def evaluate(
    text: str,
    banned: Iterable[tuple[str, str]] = (),
    labels: dict[str, float] | None = None,
    thresholds: dict[str, float] | None = None,
    *,
    allow_profile_contact: bool = False,
) -> Verdict:
    """규칙과 모델 점수로 결정한다. 검증 전 모델은 REVIEW까지만 올릴 수 있고 혼자 차단하지 못한다."""
    banned = list(banned)
    verdict = Verdict(labels=labels or {})
    counts: dict[tuple[str, str], int] = {}

    def add(code: str, decision: str) -> None:
        counts[(code, decision)] = counts.get((code, decision), 0) + 1

    outside = QUOTES.sub(" . ", text)
    direct = _scan(outside, banned)
    for code, decision in direct:
        add(code, decision)
    for quoted in QUOTES.findall(text):
        for code, decision in _scan(quoted, banned):
            lowered = _QUOTED[decision]
            if lowered != ALLOW:
                add(code, lowered)
    plain = unicodedata.normalize("NFKC", text).lower()
    kinds = contact_kinds(text)
    if allow_profile_contact:
        kinds -= {"PHONE", "EMAIL", "MESSENGER"}
    if kinds - {"BANK_ACCOUNT"}:
        add("CONTACT_INFO", SUGGEST_EDIT)
    if "BANK_ACCOUNT" in kinds:
        add("BANK_ACCOUNT", SUGGEST_EDIT)
    if REPEAT.search(plain):
        add("REPETITION", SUGGEST_EDIT)
    for label, limit in (thresholds or {}).items():
        if verdict.labels.get(label, 0.0) >= limit:
            add(f"MODEL_{label}"[:30], REVIEW)

    for (code, decision), n in sorted(counts.items()):
        verdict.rule_hits.append({"code": code, "decision": decision, "count": n})
        verdict.decision = stricter(verdict.decision, decision)
    return verdict


_classifier: ToxicityClassifier | None = None  # 초기에는 규칙만 쓴다


def set_classifier(classifier: ToxicityClassifier | None) -> None:
    global _classifier
    _classifier = classifier


def get_classifier() -> ToxicityClassifier | None:
    return _classifier
