"""한국 날짜에 따라 교체되는 게시판 투표. 운영 계정이나 별도 스케줄러가 필요 없다."""

from datetime import date, datetime, time, timedelta

from django.db import connection, transaction
from django.utils import timezone

from core.errors import ApiError

# 순서가 날짜와 연결된다. 기존 날짜의 문항을 보존하려면 새 묶음은 별도 기준일로 시작한다.
QUESTIONS = (
    ("연락 잘 되는 연인", "약속 잘 지키는 연인"),
    ("매일 짧게 통화하기", "주말에 길게 통화하기"),
    ("하루 중 짧게 자주 연락하기", "하루에 한 번 길게 연락하기"),
    ("한강에서 자전거 타기", "집에서 영화 보기"),
    ("계획대로 여행하기", "즉흥으로 떠나기"),
    ("맛집 줄 서기", "단골집 바로 가기"),
    ("손편지 받기", "깜짝 선물 받기"),
    ("비 오는 날 카페 가기", "맑은 날 공원 걷기"),
    ("둘이 보드게임 하기", "친구들과 같이 놀기"),
    ("아침에 같이 운동하기", "저녁에 같이 산책하기"),
    ("다툰 날 바로 대화하기", "하루 쉬고 이야기하기"),
    ("서로 요리해 주기", "함께 요리 배우기"),
    ("취미가 똑같은 연인", "새 취미를 알려 주는 연인"),
    ("같이 일출 보기", "같이 노을 보기"),
)


FIRST_DAY = date(2026, 12, 22)


def _options(day: date, counts: dict[int, int] | None):
    labels = QUESTIONS[(day - FIRST_DAY).days % len(QUESTIONS)]
    return [
        {"idx": i, "label": label, "votes": counts.get(i, 0) if counts is not None else None}
        for i, label in enumerate(labels, 1)
    ]


def history():
    today = timezone.localdate()
    with connection.cursor() as cur:
        cur.execute(
            """SELECT game_day, option_idx, count(*) FROM daily_balance_vote
               WHERE game_day >= %s AND game_day < %s
               GROUP BY game_day, option_idx""",
            [FIRST_DAY, today],
        )
        counts_by_day: dict[date, dict[int, int]] = {}
        for day, idx, count in cur.fetchall():
            counts_by_day.setdefault(day, {})[idx] = count
    return [
        {"day": day, "total": sum(counts.values()), "options": _options(day, counts)}
        for day, counts in sorted(counts_by_day.items(), reverse=True)
    ]


def today_poll(uid, submitted_day: date | None = None, option: int | None = None):
    day = timezone.localdate()
    with transaction.atomic(), connection.cursor() as cur:
        if submitted_day is not None:
            if submitted_day != day or option not in (1, 2):
                raise ApiError("DAILY_EXPIRED", "오늘의 문항을 다시 확인해 주세요.", 409)
            cur.execute("SELECT user_can_use(%s, 'BOARD')", [uid])
            if not cur.fetchone()[0]:
                raise ApiError("SANCTIONED", "게시판 이용이 제한되어 있어요.", 403)
            cur.execute(
                """INSERT INTO daily_balance_vote(game_day,user_id,option_idx)
                           VALUES (%s,%s,%s) ON CONFLICT DO NOTHING""",
                [day, uid, option],
            )
            if not cur.rowcount:
                raise ApiError("ALREADY_VOTED", "이미 투표했어요.", 409)
        cur.execute("SELECT option_idx FROM daily_balance_vote WHERE game_day=%s AND user_id=%s", [day, uid])
        mine = cur.fetchone()
        counts = {}
        if mine:
            cur.execute(
                """SELECT option_idx, count(*) FROM daily_balance_vote
                           WHERE game_day=%s GROUP BY option_idx""",
                [day],
            )
            counts = dict(cur.fetchall())
    return {
        "day": day,
        "closed": False,
        "my_vote": mine[0] if mine else None,
        "closes_at": timezone.make_aware(datetime.combine(day + timedelta(days=1), time.min)),
        "total": sum(counts.values()) if mine else None,
        "options": _options(day, counts if mine else None),
    }
