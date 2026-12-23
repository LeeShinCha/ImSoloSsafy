#!/usr/bin/env bash
# 설계 schema.sql ↔ Django 마이그레이션 일치 확인 + seed.sql·smoke_test.sql 실행.
# 필요: psql/createdb (PostgreSQL 16 클라이언트), PG* 환경 변수 또는 기본값(localhost, solossafy/solossafy).
set -euo pipefail
cd "$(dirname "$0")/.."
SQL_DIR="../docs/design/sql"
export PGHOST="${PGHOST:-localhost}" PGPORT="${PGPORT:-5432}" PGUSER="${PGUSER:-solossafy}" PGPASSWORD="${PGPASSWORD:-solossafy}"
REF_DB=solossafy_schema_ref
DJ_DB=solossafy_schema_django
base="postgres://${PGUSER}:${PGPASSWORD}@${PGHOST}:${PGPORT}"

for db in "$REF_DB" "$DJ_DB"; do
  dropdb --if-exists "$db"
  createdb "$db"
done

echo "== 1/3 schema.sql + 구현점 2·3·4 설계 SQL 적용 (기준 DB)"
psql -q -v ON_ERROR_STOP=1 -d "$REF_DB" -f "$SQL_DIR/schema.sql" >/dev/null
for f in 20_impl2 21_blind 22_relationship 23_blind_selection 24_friend_intro_title 25_friend_listing 30_impl3 40_impl4 41_impl4_post_image 42_daily_balance 43_board_mute_order 44_daily_balance_comment 45_daily_balance_comment_recommend; do
  psql -q -v ON_ERROR_STOP=1 -d "$REF_DB" -f "../sql/$f.sql" >/dev/null
done

echo "== 2/3 Django migrate (비교 DB)"
DATABASE_URL="$base/$DJ_DB" python manage.py migrate --noinput -v 0
python scripts/schema_parity.py "$base/$REF_DB" "$base/$DJ_DB"

echo "== 3/3 Django DB에 seed.sql + smoke_test.sql"
# 기본 문항·관심사 시드 마이그레이션은 seed.sql의 고정 id와 겹치므로 비우고 시작한다.
psql -q -v ON_ERROR_STOP=1 -d "$DJ_DB" -c "TRUNCATE question, interest RESTART IDENTITY CASCADE" >/dev/null
psql -q -v ON_ERROR_STOP=1 -d "$DJ_DB" -f "$SQL_DIR/seed.sql" -f "$SQL_DIR/smoke_test.sql" | grep -q "SMOKE TEST PASSED"
echo "SMOKE TEST PASSED (Django 마이그레이션 DB)"

for db in "$REF_DB" "$DJ_DB"; do dropdb "$db"; done
