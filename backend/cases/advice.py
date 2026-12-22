"""이별 고려 안내 카드 (2026-12-22 사용자 결정). 문구·조건 모두 서버가 정한다: 모델이 쓴 글이 아니다 (모델 프롬프트의 '이별 지시 금지'는 그대로).
작성자 본인(A)의 SOLO 결과를 읽을 때만 계산하고, 저장된 값만 쓴다 (DB·스키마 변경 없음, B 의 점수는 내보내지 않는다)."""

BREAKUP_PERSONA_CODE = "REALITY"
BREAKUP_RUBRICS = frozenset({"r1", "r2"})  # 카드를 낼 수 있는 판정 기준 버전 (명시 목록: 모르는 버전·NULL 은 내지 않는다)
BREAKUP_MIN_RESPONSIBILITY_B = 70  # 상대(B)의 책임 비율 (이상)
BREAKUP_MIN_SELF_BEHAVIOR_B = 90   # 저장된 B 의 행동 지수 (이상: 기본 90 단계만. 기본 65 + 반복 = 75 는 내지 않는다)

BREAKUP_MESSAGE = (
    "작성자님의 이야기만 놓고 보면, 상대의 행동이 꽤 무겁게 보여요. "
    "이 관계를 계속 이어 갈지, 헤어지는 것까지 포함해서 진지하게 생각해 볼 때일 수 있어요. "
    "결정은 오롯이 작성자님의 몫이에요. 혼자 정하기 어렵다면 믿을 만한 사람이나 상담 기관과 먼저 이야기해 보세요."
)


def breakup_eligible(result, rubric_version, responsibility_b, trash_b) -> bool:
    """SCORED + r1|r2 + B 책임 ≥ 70 + 저장된 B 행동 지수 ≥ 90. (안전·상태 조건은 호출한 쪽이 먼저 거른다)"""
    return (result == "SCORED" and rubric_version in BREAKUP_RUBRICS
            and responsibility_b is not None and trash_b is not None
            and responsibility_b >= BREAKUP_MIN_RESPONSIBILITY_B and trash_b >= BREAKUP_MIN_SELF_BEHAVIOR_B)
