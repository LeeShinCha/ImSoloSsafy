# 백업 서비스 (T-04)

Railway에서 `backup` 서비스를 만들고 Root Directory = `/infra/backup`, Config-as-code = `/infra/backup/railway.toml`로 지정한다.

| 변수 | 설명 |
| --- | --- |
| DATABASE_URL | `${{Postgres.DATABASE_URL}}` |
| APP_ENV | staging / production (R2 안의 폴더 이름) |
| BACKUP_AGE_RECIPIENTS | 담당자 2명의 age 공개키 (`age1...`), 공백으로 구분 |
| R2_ENDPOINT | `https://<account_id>.r2.cloudflarestorage.com` |
| R2_BUCKET | 백업 버킷 이름 |
| AWS_ACCESS_KEY_ID / AWS_SECRET_ACCESS_KEY | R2 API 토큰 (해당 버킷 읽기·쓰기만) |
| RETENTION_DAYS | 기본 7 |

키 만들기 (담당자 각자 자기 PC에서): `age-keygen -o solossafy-backup.key` → 출력된 공개키만 공유한다. 비밀키 파일은 각자 보관하고 저장소·Railway에 올리지 않는다. 복구 절차는 `docs/runbook/restore.md`.
