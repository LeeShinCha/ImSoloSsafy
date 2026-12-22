"""인터넷 연결 없이 시연할 때 사용하는 문자 2~4그램 로지스틱 회귀 분류기."""

import math
import re
from collections import Counter

from common.moderation import ToxicityClassifier

# 직접 작성한 시연용 학습 문장. 운영 환경의 평가 자료로 사용하지 않는다.
INSULTS = (
    "넌 정말 한심하다",
    "너는 쓸모없는 인간이야",
    "너 같은 인간은 답이 없다",
    "진짜 수준 떨어지는 인간",
    "너는 아무짝에도 쓸모가 없어",
    "머리가 텅 비었냐",
    "넌 왜 이렇게 멍청해",
    "사람 구실도 못하는 주제에",
    "넌 진짜 무능하다",
    "아무것도 못하는 한심한 녀석",
    "너 같은 애랑 누가 사귀냐",
    "너는 존재 자체가 민폐다",
    "너 같은 건 사라져",
    "진짜 꼴도 보기 싫은 인간",
    "너는 진짜 답도 없다",
    "너 때문에 다 망쳤어 꺼져",
    "이런 쓰레기 같은 인간",
    "네가 뭘 알아 입 좀 다물어",
    "넌 팀에 아무 도움도 안 되는 민폐야",
    "너는 머리에 든 게 없니",
)
NORMAL = (
    "너는 정말 좋은 사람이야",
    "나도 그렇게 생각해",
    "그 말은 상처가 돼요",
    "너 같은 친구가 있어서 정말 다행이야",
    "그렇게 말하지 말아 주세요",
    "오늘 저녁 같이 먹자",
    "아무것도 못한 것 같아 속상해",
    "이 문제는 아직 답이 없어",
    "회의가 늦게 끝났어",
    "연락을 자주 하는 게 좋아요",
    "저도 산책 좋아해요",
    "다음에 같이 놀자",
    "주말에 데이트 어디서 할까요",
    "네가 알려준 방법이 도움이 됐어요",
    "수준에 맞는 문제 추천해줘",
    "친구랑 카페에 갈 거예요",
    "난 그 사람을 좋아해",
    "오늘도 수고했어",
    "고민을 들어주세요",
    "나 때문에 민폐가 될까 봐 걱정돼",
    "이런 상황이면 어떻게 사과하면 좋을까요",
)


def features(sentence):
    text = re.sub(r"\W+", "", sentence.lower())
    return {text[i : i + n] for n in (2, 3, 4) for i in range(len(text) - n + 1)}


def sigmoid(x):
    return 1 / (1 + math.exp(-max(-30, min(x, 30))))


class LocalClassifier(ToxicityClassifier):
    name = "ko-char-logistic"
    version = "1"
    enabled = True

    def __init__(self):
        samples = [(features(s), y) for y, group in enumerate((NORMAL, INSULTS)) for s in group]
        self.weights = Counter()
        for _ in range(100):
            gradient = Counter()
            for grams, label in samples:
                error = label - self.score(grams)
                for gram in grams:
                    gradient[gram] += error
            for gram, delta in gradient.items():
                self.weights[gram] += 0.12 * (delta - 0.025 * self.weights[gram])

    def score(self, grams):
        return sigmoid(-4.0 + sum(self.weights[g] for g in grams))

    def predict(self, text):
        # 긴 글은 짧은 구간으로 나눠 다른 문장의 영향이 섞이지 않게 한다.
        parts = re.split(r"[.!?\n]+", text)
        values = (self.score(features(p[i : i + 60])) for p in parts for i in range(0, len(p), 40))
        return {"INSULT": round(max(values, default=0), 4)}
