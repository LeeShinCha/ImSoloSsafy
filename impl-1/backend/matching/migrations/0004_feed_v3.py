"""T1-10 관심 철회, 연결 해제, 연락 수단 공유, 노출 기록."""

import core.db
import django.db.models.deletion
import django.utils.timezone
from django.db import migrations, models


GUARD = r"""
-- 철회는 아직 매칭 전일 때만
CREATE FUNCTION reaction_withdraw_guard() RETURNS trigger
  LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.withdrawn_at IS NOT NULL AND OLD.withdrawn_at IS NULL
     AND EXISTS (SELECT 1 FROM match_pair WHERE user_a = LEAST(NEW.from_user, NEW.to_user)
                    AND user_b = GREATEST(NEW.from_user, NEW.to_user) AND status = 'ACTIVE') THEN
    RAISE EXCEPTION 'ALREADY_MATCHED' USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER reaction_withdraw_guard_trg
  BEFORE UPDATE OF withdrawn_at ON reaction
  FOR EACH ROW EXECUTE FUNCTION reaction_withdraw_guard();

-- 차단 시 두 사람 사이 정리 (core.hooks USER_BLOCKED에서 같은 트랜잭션으로 호출)
CREATE FUNCTION dating_purge_pair(p_a UUID, p_b UUID, p_reason TEXT DEFAULT 'BLOCK') RETURNS VOID
  LANGUAGE plpgsql AS $$
BEGIN
  UPDATE match_pair SET status = 'ENDED', ended_at = now(), ended_reason = p_reason
   WHERE user_a = LEAST(p_a, p_b) AND user_b = GREATEST(p_a, p_b) AND status = 'ACTIVE';
  DELETE FROM match_contact mc USING match_pair m
   WHERE mc.match_id = m.id AND m.user_a = LEAST(p_a, p_b) AND m.user_b = GREATEST(p_a, p_b);
  DELETE FROM match_candidate WHERE (user_id = p_a AND candidate_id = p_b) OR (user_id = p_b AND candidate_id = p_a);
  DELETE FROM reaction WHERE (from_user = p_a AND to_user = p_b) OR (from_user = p_b AND to_user = p_a);
  DELETE FROM recommendation_exposure
   WHERE (viewer_id = p_a AND candidate_id = p_b) OR (viewer_id = p_b AND candidate_id = p_a);
END $$;
"""
DROP_GUARD = """
DROP FUNCTION IF EXISTS dating_purge_pair(UUID, UUID, TEXT);
DROP TRIGGER IF EXISTS reaction_withdraw_guard_trg ON reaction;
DROP FUNCTION IF EXISTS reaction_withdraw_guard();
"""


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0004_v3_db_functions'),
        ('matching', '0003_dating_functions'),
    ]

    operations = [
        migrations.CreateModel(
            name='MatchContact',
            fields=[
                ('pk', models.CompositePrimaryKey('match_id', 'user_id', blank=True, editable=False, primary_key=True, serialize=False)),
                ('match', models.ForeignKey(db_index=False, on_delete=django.db.models.deletion.CASCADE, related_name='+', to='matching.matchpair')),
                ('user', models.ForeignKey(db_index=False, on_delete=django.db.models.deletion.CASCADE, related_name='+', to='accounts.appuser')),
                ('contact_note', models.CharField(max_length=100)),
                ('agreed_at', models.DateTimeField(db_default=core.db.DbNow(), default=django.utils.timezone.now)),
            ],
            options={
                'db_table': 'match_contact',
            },
        ),
        migrations.CreateModel(
            name='RecommendationExposure',
            fields=[
                ('pk', models.CompositePrimaryKey('viewer_id', 'candidate_id', blank=True, editable=False, primary_key=True, serialize=False)),
                ('viewer', models.ForeignKey(db_index=False, on_delete=django.db.models.deletion.CASCADE, related_name='+', to='accounts.appuser')),
                ('candidate', models.ForeignKey(db_index=False, on_delete=django.db.models.deletion.CASCADE, related_name='+', to='accounts.appuser')),
                ('shown_count', models.IntegerField(db_default=1, default=1)),
                ('last_shown_at', models.DateTimeField(db_default=core.db.DbNow(), default=django.utils.timezone.now)),
            ],
            options={
                'db_table': 'recommendation_exposure',
            },
        ),
        migrations.RemoveIndex(
            model_name='reaction',
            name='reaction_to_idx',
        ),
        migrations.AddField(
            model_name='matchpair',
            name='ended_by',
            field=models.UUIDField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='matchpair',
            name='ended_reason',
            field=models.CharField(blank=True, max_length=10, null=True),
        ),
        migrations.AddField(
            model_name='matchpair',
            name='ended_at',
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.RunSQL(
            "UPDATE match_pair SET ended_at = now() WHERE status = 'ENDED'", migrations.RunSQL.noop
        ),
        migrations.AddField(
            model_name='reaction',
            name='withdrawn_at',
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddIndex(
            model_name='reaction',
            index=models.Index(condition=models.Q(('withdrawn_at__isnull', True)), fields=['to_user', 'kind'], name='reaction_to_idx'),
        ),
        migrations.AddConstraint(
            model_name='matchpair',
            constraint=models.CheckConstraint(condition=models.Q(('status__in', ['ACTIVE', 'ENDED'])), name='match_pair_status_check'),
        ),
        migrations.AddConstraint(
            model_name='matchpair',
            constraint=models.CheckConstraint(condition=models.Q(('ended_reason__in', ['UNMATCH', 'BLOCK', 'WITHDRAW', 'SHUTDOWN'])), name='match_pair_ended_reason_check'),
        ),
        migrations.AddConstraint(
            model_name='matchpair',
            constraint=models.CheckConstraint(condition=models.Q(models.Q(('ended_at__isnull', False), ('status', 'ENDED')), models.Q(models.Q(('status', 'ENDED'), _negated=True), ('ended_at__isnull', True)), _connector='OR'), name='match_pair_ended_at_check'),
        ),
        migrations.AddConstraint(
            model_name='reaction',
            constraint=models.CheckConstraint(condition=models.Q(('withdrawn_at__isnull', True), ('kind', 'LIKE'), _connector='OR'), name='reaction_withdraw_like_only'),
        ),
        migrations.RunSQL(GUARD, DROP_GUARD),
    ]
