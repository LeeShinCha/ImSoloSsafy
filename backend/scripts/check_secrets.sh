#!/usr/bin/env bash
# R-02 비밀값 유출 검사: 저장소에 올라간 파일에서 실제 API 키·비공개 키 형태를 찾는다.
# 찾으면 파일:줄만 보여 주고(값은 가림) 실패한다. CI(security 작업)와 로컬에서 같이 쓴다.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
PATTERN='sk-ant-[A-Za-z0-9_-]{20,}|sk-(proj-)?[A-Za-z0-9]{32,}|AKIA[0-9A-Z]{16}|ghp_[A-Za-z0-9]{36}|github_pat_[A-Za-z0-9_]{50,}|xox[baprs]-[A-Za-z0-9-]{10,}|AIza[0-9A-Za-z_-]{35}|-----BEGIN (RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----'
hits=$(git grep -nIE "$PATTERN" -- . ':!*package-lock.json' ':!backend/uv.lock' ':!backend/scripts/check_secrets.sh' || true)
if [ -n "$hits" ]; then
  echo "비밀값으로 보이는 문자열이 있어요 (값은 가렸어요):"
  echo "$hits" | cut -d: -f1,2
  exit 1
fi
# 비밀값이 든 파일 자체가 올라갔는지
# React Native 기본 debug.keystore는 모두가 같은 공개 키라 뺀다 (출시 서명 키는 저장소에 두지 않는다)
files=$(git ls-files | grep -E '(^|/)\.env$|(^|/)\.env\.(local|prod|production|staging)$|\.pem$|\.p12$|\.keystore$|\.jks$|service-account.*\.json$' | grep -v '/debug\.keystore$' || true)
if [ -n "$files" ]; then
  echo "올리면 안 되는 비밀 파일이 있어요:"
  echo "$files"
  exit 1
fi
echo "비밀값 검사 통과"
