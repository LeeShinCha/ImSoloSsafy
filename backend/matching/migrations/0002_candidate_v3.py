"""T1-08 추천 후보: 방향 점수, 공통 응답 수, 공개 가능한 사유. 가치관 일치율은 0~1 → %로 바꾼다."""

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("matching", "0001_initial")]

    operations = [
        migrations.AlterField(
            "matchcandidate",
            "value_match_rate",
            models.DecimalField(blank=True, decimal_places=2, max_digits=5, null=True),
        ),
        migrations.AddField(
            "matchcandidate", "score_ab", models.DecimalField(db_default=0, decimal_places=4, default=0, max_digits=5)
        ),
        migrations.AddField(
            "matchcandidate", "score_ba", models.DecimalField(db_default=0, decimal_places=4, default=0, max_digits=5)
        ),
        migrations.AddField("matchcandidate", "common_answers", models.SmallIntegerField(db_default=0, default=0)),
        migrations.AddField(
            "matchcandidate",
            "reasons",
            models.JSONField(db_default=models.Value([], models.JSONField()), default=list),
        ),
        migrations.AddConstraint(
            "matchcandidate",
            models.CheckConstraint(
                condition=models.Q(("score__gte", 0), ("score__lte", 1)), name="match_candidate_score_check"
            ),
        ),
        migrations.RunSQL(
            "UPDATE match_candidate SET value_match_rate = value_match_rate * 100",
            "UPDATE match_candidate SET value_match_rate = value_match_rate / 100",
        ),
    ]
