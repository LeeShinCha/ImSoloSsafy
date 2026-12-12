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
    ("ABUSE", SUGGEST_EDIT, ("지랄", "닥쳐", "ㅅㅂ", "ㅂㅅ", "ㅈㄹ")),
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
    return bool(w) and any(_matches(fold(t), w) for t in (text, _recompose(text)))


def _scan(text: str, banned: Iterable[tuple[str, str]]) -> list[tuple[str, str]]:
    variants = [fold(text), fold(_recompose(text))]
    entries = [(code, decision, w) for code, decision, words in LEXICON for w in words]
    entries += [("BANNED_WORD", SUGGEST_EDIT if sev == "SUGGEST" else BLOCK, w) for w, sev in banned]
    hits = []
    for code, decision, raw in entries:
        word = fold(raw).text
        if word and any(_matches(v, word) for v in variants):
            hits.append((code, decision))
    return hits


def evaluate(
    text: str,
    banned: Iterable[tuple[str, str]] = (),
    labels: dict[str, float] | None = None,
    thresholds: dict[str, float] | None = None,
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
    if any(rx.search(plain) for rx in CONTACT):
        add("CONTACT_INFO", SUGGEST_EDIT)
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
