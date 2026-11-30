#!/usr/bin/env bash
# 사용: AGE_IDENTITY_FILE=key.txt TARGET_DATABASE_URL=... restore.sh <R2 객체 키>
# 빈 DB에 복구한다. 운영 DB에 바로 덮어쓰지 말 것 (docs/runbook/restore.md).
set -euo pipefail
: "${AGE_IDENTITY_FILE:?}" "${TARGET_DATABASE_URL:?}" "${R2_ENDPOINT:?}" "${R2_BUCKET:?}"
KEY="${1:?R2 object key}"
export AWS_DEFAULT_REGION=auto
aws s3 cp "s3://${R2_BUCKET}/${KEY}" - --endpoint-url "$R2_ENDPOINT" --only-show-errors \
  | age -d -i "$AGE_IDENTITY_FILE" \
  | pg_restore --no-owner --no-privileges --exit-on-error -d "$TARGET_DATABASE_URL"
echo "restored ${KEY}"
