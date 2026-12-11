"""기본 금칙어 (1차 규칙). 운영 중에는 banned_word 테이블에서 더하고 뺀다.

BLOCK: 그 자체로 욕설·성적 비하라 바로 막는다 / SUGGEST: 문맥에 따라 쓰일 수 있어 수정 권고만.
띄어쓰기·숫자·기호 끼우기는 moderation.squash 가 지운 뒤 비교한다. 오탐 예외(시발점 등)는 moderation.ALLOW_PHRASES.
"""

from django.db import migrations

BLOCK = [
    "씨발", "시발", "씨빨", "씨팔", "시팔", "ㅅㅂ", "ㅆㅂ", "ㅆ발", "씨바", "시바라", "썅", "쌍년", "쌍놈",
    "병신", "븅신", "빙신", "ㅂㅅ", "좆", "좃같", "존나", "ㅈㄴ", "개새끼", "개새기", "개색기", "개색끼",
    "지랄", "ㅈㄹ", "미친년", "미친놈", "엠창", "니애미", "느금마", "애미없", "애비없", "창녀", "걸레년",
    "한남충", "김치녀", "된장녀", "맘충", "틀딱", "급식충", "장애인새끼",
]
# 일상어와 겹치는 말(보지마·자지마·애자일·바닥·살찐다 등)은 넣지 않는다 — 그런 건 AI 판정에 맡긴다
SUGGEST = ["새끼", "꺼져", "닥쳐", "개소리", "또라이", "찐따", "멍청", "등신", "정신병자", "섹스", "ㅗㅗ"]


def seed(apps, schema_editor):
    with schema_editor.connection.cursor() as cur:
        for words, sev in ((BLOCK, "BLOCK"), (SUGGEST, "SUGGEST")):
            for w in words:
                cur.execute("INSERT INTO banned_word (word, severity) VALUES (%s, %s) ON CONFLICT (word) DO NOTHING", [w, sev])


def unseed(apps, schema_editor):
    with schema_editor.connection.cursor() as cur:
        cur.execute("DELETE FROM banned_word WHERE word = ANY(%s)", [BLOCK + SUGGEST])


class Migration(migrations.Migration):
    dependencies = [("board", "0002_initial"), ("common", "0002_initial")]
    operations = [migrations.RunPython(seed, unseed)]
