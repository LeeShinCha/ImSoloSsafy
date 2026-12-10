"""콘텐츠 사전 검증 (C-06 ModerationService 의 구현점 2·4용 구현. 팀 공통 기반이 오면 합친다).

1차 규칙: 유니코드 정규화(NFKC)·자모/기호 끼우기 제거·반복 문자 축약 → 연락처 패턴, 금칙어(banned_word), 도배
2차 분류: ToxicityClassifier (ONNX 모델이 있으면 워커에서만 로드, 없으면 규칙만)
3차 정책: 유형별 임계값(service_config.MODERATION_THRESHOLDS) → ALLOW / SUGGEST_EDIT / BLOCK / REVIEW
결과는 moderation_result 에 규칙 코드·점수만 기록한다(원문 조각 없음).
"""

from __future__ import annotations

import json
import os
import re
import threading
import unicodedata
from dataclasses import dataclass, field

from django.db import connection

LABELS = ("PROFANITY", "INSULT", "APPEARANCE", "SEXUAL", "HATE", "HARASSMENT", "THREAT", "TARGETED")
# 사용자에게 보여 줄 표현 유형 코드
REASON_CODE = {
    "PROFANITY": "PROFANITY", "INSULT": "INSULT", "APPEARANCE": "APPEARANCE_ABUSE", "SEXUAL": "SEXUAL_HARASSMENT",
    "HATE": "HATE_SPEECH", "HARASSMENT": "HARASSMENT", "THREAT": "THREAT", "TARGETED": "TARGETED_ATTACK",
}
# 기본 임계값 (T4-01 결과로 service_config 에서 덮어쓴다): suggest 이상 → 수정 권고, block 이상 → 등록 제한
DEFAULT_THRESHOLDS = {lbl: {"suggest": 0.5, "block": 0.85} for lbl in LABELS}
DEFAULT_THRESHOLDS["THREAT"] = {"suggest": 0.4, "block": 0.7}

PHONE_RE = re.compile(r"(?:\+?82[-\s]?)?0?1[016789][-\s.]?\d{3,4}[-\s.]?\d{4}")
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
URL_RE = re.compile(r"(?:https?://|www\.)\S+|open\.kakao\.com/\S*", re.I)
KAKAO_ID_RE = re.compile(r"(?:카톡|카카오톡|kakao|katalk|인스타|insta(?:gram)?|ig)\s*(?:아이디|id)?\s*[:：]?\s*@?[a-z0-9._]{3,}", re.I)
_FILLER_RE = re.compile(r"[\s.\-_*~!@#$%^&+=|\\/,'\"`·ㆍ:;0-9]")
_REPEAT_RE = re.compile(r"(.)\1{2,}")

# 이 정도 길이 + 같은 문장 반복 비율이면 도배
FLOOD_MIN_LEN, FLOOD_RATIO = 40, 0.6


def normalize(text: str) -> str:
    s = unicodedata.normalize("NFKC", text or "")
    s = _REPEAT_RE.sub(r"\1\1", s)
    return re.sub(r"\s+", " ", s).strip()


def squash(text: str) -> str:
    """금칙어 우회(띄어쓰기·기호·숫자 끼우기) 대비: 공백·기호·숫자를 뺀다."""
    return _FILLER_RE.sub("", normalize(text)).lower()


@dataclass
class Result:
    decision: str
    rule_hits: list[str] = field(default_factory=list)
    labels: dict[str, float] = field(default_factory=dict)
    reason_codes: list[str] = field(default_factory=list)
    model_name: str | None = None
    model_version: str | None = None
    id: int | None = None


# ---------- 2차 분류기 ----------
class ToxicityClassifier:
    name = "none"
    version = "0"

    def predict(self, text: str) -> dict[str, float]:
        return {}


class OnnxToxicityClassifier(ToxicityClassifier):
    """T4-01 에서 고른 ONNX INT8 모델. 워커 프로세스에서만 만든다(API 프로세스에서 장시간 추론 금지)."""

    def __init__(self, model_dir: str):
        import numpy as np  # noqa: F401
        import onnxruntime as ort
        from transformers import AutoTokenizer

        files = [f for f in os.listdir(model_dir) if f.endswith(".onnx")]
        so = ort.SessionOptions()
        so.intra_op_num_threads = int(os.environ.get("MODERATION_THREADS", "1"))
        self.sess = ort.InferenceSession(os.path.join(model_dir, files[0]), so, providers=["CPUExecutionProvider"])
        self.tok = AutoTokenizer.from_pretrained(model_dir)
        self.inputs = {i.name for i in self.sess.get_inputs()}
        meta = os.path.join(model_dir, "model_meta.json")
        info = json.load(open(meta, encoding="utf-8")) if os.path.exists(meta) else {}
        self.name = info.get("name", os.path.basename(model_dir.rstrip("/\\")))
        self.version = info.get("version", "1")
        self.labels = info.get("labels", list(LABELS))

    def predict(self, text: str) -> dict[str, float]:
        import numpy as np

        enc = self.tok(text, truncation=True, max_length=256, return_tensors="np")
        logits = self.sess.run(None, {k: v for k, v in enc.items() if k in self.inputs})[0][0]
        probs = 1 / (1 + np.exp(-logits))
        return {lbl: round(float(p), 4) for lbl, p in zip(self.labels, probs)}


_classifier: ToxicityClassifier | None = None
_lock = threading.Lock()


def get_classifier() -> ToxicityClassifier:
    global _classifier
    if _classifier is None:
        with _lock:
            if _classifier is None:
                path = os.environ.get("MODERATION_MODEL_DIR")
                _classifier = OnnxToxicityClassifier(path) if path and os.path.isdir(path) else ToxicityClassifier()
    return _classifier


def set_classifier(clf: ToxicityClassifier | None) -> None:
    """테스트용."""
    global _classifier
    _classifier = clf


# ---------- 규칙 ----------
def _banned_words() -> list[tuple[str, str]]:
    with connection.cursor() as cur:
        cur.execute("SELECT word, severity FROM banned_word")
        return [(squash(w), sev) for w, sev in cur.fetchall()]


def _thresholds() -> dict:
    with connection.cursor() as cur:
        cur.execute("SELECT value FROM service_config WHERE key = 'MODERATION_THRESHOLDS'")
        row = cur.fetchone()
    t = {k: dict(v) for k, v in DEFAULT_THRESHOLDS.items()}
    if row:
        val = row[0] if isinstance(row[0], dict) else json.loads(row[0])
        for k, v in val.items():
            t.setdefault(k, {}).update(v)
    return t


def rule_check(text: str, *, forbid_contact: bool = False) -> tuple[list[str], str]:
    """(규칙 코드들, 규칙 결정). 결정: ALLOW / SUGGEST_EDIT / BLOCK."""
    norm = normalize(text)
    hits, decision = [], "ALLOW"

    def bump(d):
        nonlocal decision
        order = ["ALLOW", "SUGGEST_EDIT", "BLOCK"]
        decision = max(decision, d, key=order.index)

    contact = []
    if PHONE_RE.search(norm):
        contact.append("CONTACT_PHONE")
    if EMAIL_RE.search(norm):
        contact.append("CONTACT_EMAIL")
    if URL_RE.search(norm):
        contact.append("CONTACT_URL")
    if KAKAO_ID_RE.search(norm):
        contact.append("CONTACT_SNS_ID")
    if contact:
        hits += contact
        bump("BLOCK" if forbid_contact else "SUGGEST_EDIT")

    sq = squash(text)
    for word, sev in _banned_words():
        if word and word in sq:
            hits.append("BANNED_WORD")
            bump("BLOCK" if sev == "BLOCK" else "SUGGEST_EDIT")
            break

    sentences = [s for s in re.split(r"[.!?\n]+", norm) if s.strip()]
    if len(norm) >= FLOOD_MIN_LEN and sentences:
        top = max(sentences.count(s) for s in set(sentences))
        if top >= 3 and top / len(sentences) >= FLOOD_RATIO:
            hits.append("FLOOD")
            bump("BLOCK")
    return hits, decision


def decide(rule_hits, rule_decision, scores: dict[str, float]) -> tuple[str, list[str]]:
    t = _thresholds()
    decision, reasons = rule_decision, []
    order = ["ALLOW", "SUGGEST_EDIT", "REVIEW", "BLOCK"]
    for lbl, p in scores.items():
        th = t.get(lbl)
        if not th:
            continue
        if p >= th["block"]:
            # 특정인 공격·위협은 모델 단독으로 막지 않고 사람 검토로 보낸다 (모델 단독 영구 조치 금지)
            d = "REVIEW" if lbl in ("TARGETED", "THREAT") else "BLOCK"
        elif p >= th["suggest"]:
            d = "SUGGEST_EDIT"
        else:
            continue
        reasons.append(REASON_CODE[lbl])
        decision = max(decision, d, key=order.index)
    if "BANNED_WORD" in rule_hits and "PROFANITY" not in reasons:
        reasons.append("PROFANITY")
    if any(h.startswith("CONTACT_") for h in rule_hits):
        reasons.append("PERSONAL_INFO")
    if "FLOOD" in rule_hits:
        reasons.append("SPAM")
    return decision, reasons


def check(content_type: str, content_id, version: int, text: str, *, use_model: bool = True,
          forbid_contact: bool = False) -> Result:
    content_id = str(content_id)
    if len(content_id) > 64:  # moderation_result.content_id VARCHAR(64)
        import hashlib

        content_id = hashlib.sha256(content_id.encode()).hexdigest()
    hits, rd = rule_check(text, forbid_contact=forbid_contact)
    clf = get_classifier() if use_model else ToxicityClassifier()
    scores = clf.predict(normalize(text)) if rd != "BLOCK" else {}
    decision, reasons = decide(hits, rd, scores)
    res = Result(decision, hits, scores, reasons, clf.name if scores else None, clf.version if scores else None)
    with connection.cursor() as cur:
        cur.execute(
            """INSERT INTO moderation_result (content_type, content_id, content_version, rule_hits, labels,
                                              model_name, model_version, decision, reason_codes)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
               ON CONFLICT (content_type, content_id, content_version) DO UPDATE
                 SET rule_hits = EXCLUDED.rule_hits, labels = EXCLUDED.labels, model_name = EXCLUDED.model_name,
                     model_version = EXCLUDED.model_version, decision = EXCLUDED.decision,
                     reason_codes = EXCLUDED.reason_codes
               RETURNING id""",
            [content_type, str(content_id), version, json.dumps(hits), json.dumps(scores), res.model_name,
             res.model_version, decision, reasons],
        )
        res.id = cur.fetchone()[0]
    return res


def check_text(content_type: str, content_id: str, text: str, version: int = 1, *, forbid_contact: bool = False):
    """짧은 글(자기소개·소개글·모집·신청 메시지) 동기 검증: 규칙만, 결과를 기록하고 막히면 422."""
    from common.errors import ApiError

    res = check(content_type, content_id, version, text, use_model=False, forbid_contact=forbid_contact)
    if res.decision == "BLOCK":
        raise ApiError("MODERATION_BLOCKED", "등록할 수 없는 표현이 있어요", status=422,
                       moderation_id=res.id, reason_codes=res.reason_codes)
    if res.decision == "SUGGEST_EDIT":
        raise ApiError("MODERATION_SUGGEST_EDIT", "표현을 다듬어 주세요", status=422, reason_codes=res.reason_codes)
    return res
