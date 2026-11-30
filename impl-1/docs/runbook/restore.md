# 백업 복구 절차 (T-04)

백업: 매일 03:30 KST, `pg_dump -Fc` → age 암호화(담당자 2명 공개키) → R2 `<APP_ENV>/solossafy-<UTC시각>.dump.age`, 7일 보관.
복호화 비밀키는 담당자 2명만 가지고 있다. 둘 중 한 명의 키로 복구할 수 있다.

## 1. 복구 리허설 (staging, 출시 전 1회 필수 · T-04 완료 조건)

1. Railway staging 프로젝트에 빈 PostgreSQL 서비스 `restore-test`를 추가한다.
2. 담당자 PC에서 (age, aws-cli, PostgreSQL 16 클라이언트 필요):
   ```bash
   export R2_ENDPOINT=https://<account_id>.r2.cloudflarestorage.com R2_BUCKET=<버킷>
   export AWS_ACCESS_KEY_ID=... AWS_SECRET_ACCESS_KEY=... AWS_DEFAULT_REGION=auto
   aws s3 ls "s3://$R2_BUCKET/staging/" --endpoint-url "$R2_ENDPOINT"     # 가장 최근 파일 고르기
   AGE_IDENTITY_FILE=~/solossafy-backup.key \
   TARGET_DATABASE_URL='<restore-test의 공개 DATABASE_URL>' \
   infra/backup/restore.sh staging/solossafy-YYYYMMDDTHHMMSSZ.dump.age
   ```
3. 확인: `psql "$TARGET_DATABASE_URL" -c "select count(*) from app_user"` 값이 원본과 같고, 트리거 3개(`app_user_before_delete_trg`, `report_scrub_trg`, `crush_slot_limit_trg`)가 있다.
4. 결과(날짜, 파일 이름, 걸린 시간, 확인한 사람)를 아래 기록표에 적고 `restore-test` 서비스를 삭제한다.

## 2. 실제 장애 복구 (production)

1. web·worker·cron 서비스를 모두 중지한다 (쓰기 차단).
2. 새 PostgreSQL 서비스를 만들어 위 2단계로 복구한다. 기존 DB에 바로 덮어쓰지 않는다.
3. 확인 후 web·worker의 `DATABASE_URL`을 새 DB로 바꾸고 다시 배포한다. `python manage.py migrate --check`가 통과해야 한다.
4. 마지막 백업 이후 데이터는 사라진다. 사용자 공지 문안을 준비한다.
5. 백업 시점 이후 탈퇴한 사용자가 복구 DB에 다시 생긴다. 그 기간의 탈퇴 요청(감사 로그·웹 삭제 요청 기록)을 확인해 다시 삭제한다 (ADR-010).

## 기록표

| 날짜 | 환경 | 백업 파일 | 소요 시간 | 확인자 | 결과 |
| --- | --- | --- | --- | --- | --- |
| | staging | | | | |
