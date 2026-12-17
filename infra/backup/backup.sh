#!/usr/bin/env bash
# pg_dump → age 암호화 → Cloudflare R2 업로드, RETENTION_DAYS(기본 7일) 지난 백업 삭제.
# 필요한 변수: DATABASE_URL, BACKUP_AGE_RECIPIENTS(공개키, 공백 구분 2개 이상 권장),
#              R2_ENDPOINT, R2_BUCKET, AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY, APP_ENV
# 복호화 키(비밀키)는 이 서비스에 두지 않는다. 담당자 2명만 보관한다.
set -euo pipefail
: "${DATABASE_URL:?}" "${BACKUP_AGE_RECIPIENTS:?}" "${R2_ENDPOINT:?}" "${R2_BUCKET:?}"
RETENTION_DAYS="${RETENTION_DAYS:-7}"
PREFIX="${APP_ENV:-staging}/"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
KEY="${PREFIX}solossafy-${STAMP}.dump.age"
export AWS_DEFAULT_REGION=auto

recipients=()
for r in $BACKUP_AGE_RECIPIENTS; do recipients+=(-r "$r"); done

echo "backup start ${KEY}"
pg_dump --format=custom --no-owner --no-privileges "$DATABASE_URL" \
  | age "${recipients[@]}" \
  | aws s3 cp - "s3://${R2_BUCKET}/${KEY}" --endpoint-url "$R2_ENDPOINT" --only-show-errors
echo "uploaded ${KEY}"

# 보관 기간 지난 백업 삭제 (R2 버킷 수명 주기 규칙도 같이 걸어 두는 것을 권장)
cutoff="$(date -u -d "-${RETENTION_DAYS} days" +%Y%m%dT%H%M%SZ)"
aws s3api list-objects-v2 --bucket "$R2_BUCKET" --prefix "$PREFIX" --endpoint-url "$R2_ENDPOINT" \
    --query 'Contents[].Key' --output text \
  | tr '\t' '\n' | grep -E 'solossafy-[0-9TZ]+\.dump\.age$' | while read -r old; do
      ts="$(basename "$old" | sed -E 's/solossafy-([0-9TZ]+)\.dump\.age/\1/')"
      if [[ "$ts" < "$cutoff" ]]; then
        aws s3 rm "s3://${R2_BUCKET}/${old}" --endpoint-url "$R2_ENDPOINT" --only-show-errors
        echo "deleted ${old}"
      fi
    done
echo "backup done"
