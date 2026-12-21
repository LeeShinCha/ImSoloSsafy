# 나는 쏠로싸피 구현점 1 설계 v2.1 (Django·PostgreSQL)

> **v3 개정 진행 중 (2026-12-11).** 목표 설계는 `v3/`(구현점 1~4 통합: 기능명세서·작업명세서·SQL 89개 테이블·다이어그램)이다.
> 다이어그램 PNG와 전체 PDF는 용량 때문에 저장소에 넣지 않았다(팀 공유 드라이브의 `나는쏠로싸피-설계v3-전체.pdf`).
> schema-check의 기준은 계속 이 폴더의 `sql/schema.sql`이다. T1 작업이 v3로 바꾼 테이블만 `sql/schema.sql`에 v3 정의로 옮긴다
> (열 순서는 Django 마이그레이션이 만드는 순서를 따른다). 작업별 진행은 `v3/작업명세서-v3.md` 2장(T1)을 본다.

- 설계 문서: https://claude.ai/artifact/PC1kxeBxeiDqqj8QUaKZTz
- 작업 지시서: https://claude.ai/artifact/WrW66mvsn22v5NTrzXvu2o
- ADR 모음: https://claude.ai/artifact/WJQAtkdny9m6EL9qNovFsC

## 구성
- diagrams/*.mmd  : Mermaid 원본 (모듈 경계, ERD 핵심 25개 테이블, 유스케이스, 클래스 2종, 시퀀스 9종)
- diagrams/png/   : 렌더링된 PNG (mermaid-cli 11.4.2)
- sql/schema.sql  : PostgreSQL 16 스키마 (33개 테이블 + 정합성·파기 함수/트리거)
> 2026-12-21: 짝사랑(crush) 기능을 뺐다 (v3 기능명세서 Q18). 아래 다이어그램(seq-05-crush 등)과 v3/sql의 crush 부분은 예전 설계 기록이고,
> 지금 기준은 sql/schema.sql 이다.

- sql/seed.sql    : 가상 샘플 데이터 (사용자 8명, 같은 반·차단·신고·OTP 사례 포함)
- sql/smoke_test.sql : 제약·탈퇴·정리 작업 검증 (끝에 ROLLBACK)

```bash
createdb solossafy_check
psql -v ON_ERROR_STOP=1 -d solossafy_check -f sql/schema.sql -f sql/seed.sql -f sql/smoke_test.sql
# 마지막 줄에 SMOKE TEST PASSED
```

repo의 docs/design/ 에 그대로 넣어 쓰는 것을 권장합니다. 함수·트리거는 Django 마이그레이션의 RunSQL로 옮깁니다.

## v2.1 변경 사항 (2026-11-30 검증 결과 반영)

| # | 검증 지적 | 반영 내용 | 반영 위치 |
| --- | --- | --- | --- |
| 1 | 탈퇴 후 신고 원문(report.detail) 잔존 | 신고자·대상자 중 한 명이라도 탈퇴하면 트리거가 detail을 즉시 NULL, detail_purged_at 기록. 미처리 신고는 DISMISSED로 종결. 사유 코드·조치는 남김(재가입 제한·이력용). 처리 완료 신고도 30일 후 밤 정리 작업이 원문 삭제 | schema.sql report, report_scrub_trg, run_nightly_housekeeping / seq-06, seq-09, ERD |
| 2 | OTP 기록에 이메일 원문 잔존 | otp_code.email → email_hash(email_digest = SHA-256(lower(email))). 탈퇴 시 트리거로 즉시 삭제, 1시간마다 purge_otp()가 24시간 지난 행 삭제 | schema.sql otp_code, app_user_before_delete_trg, purge_otp / seq-01, seq-09 |
| 3 | (2026-12-21 짝사랑 기능 제거로 해당 없음) 탈퇴자를 지정한 짝사랑 슬롯 잔존 | 대상 FK는 계속 두지 않음(누가 누구를 골랐는지 DB만으로 모르게, ADR-008). 탈퇴 트랜잭션에서 CrushService.purge_targeting()이 모든 사용자 u에 대해 HMAC(u:탈퇴자)를 계산해 삭제, 쿨다운 없이 자리 반환. 목록 조회 시 복호화 안전망. 최대 3명은 트리거로 강제 | schema.sql crush 절, crush_slot_limit_trg / seq-05, seq-09(신규), class-services |
| 4 | 자기 자신 좋아요·차단·추천 허용 | CHECK 추가: reaction, block, match_candidate, report | schema.sql |
| 5 | D-7 쓰기 잠금이 탈퇴를 막을 위험 | 잠금 예외 명시: 탈퇴, 차단, 신고, 로그인·토큰 갱신, 조회 | seq-08, seq-09, usecase |
| 6 | 10분 반영 약속 vs 10분 cron | 재계산 cron 5분 주기로 변경 | seq-02 |
| 7 | question.source_batch_id FK 없음 | content_batch(id) FK, ON DELETE SET NULL | schema.sql, ERD |
| 8 | 쿨다운·지난 job 정리 없음 | run_nightly_housekeeping(): 지난 쿨다운, DONE 7일·FAILED 30일 지난 job, 처리 30일 지난 신고 원문, 오래된 OTP | schema.sql / usecase UC33, class-services |
| 9 | TOP 5 항목 AGE vs 소개서 점수 요소 4개 | TOP 5 = 가치관·사랑의 언어·관심사·이상형 조건·나이 근접도 5개로 확정, CHECK로 고정. 소개서에 "나이 근접도" 추가 필요 | schema.sql ideal_priority |
| - | ERD에 8개 테이블 없음 | ERD 제목에 "핵심 25개 테이블"과 생략 목록 표시 | erd.mmd |
| - | v2에 seed.sql 없음 | seed.sql + smoke_test.sql 추가 | sql/ |

기타: report.reason·status·action 허용값 CHECK 추가.

### 구현 시 지켜야 할 것 (M1 탈퇴 작업 테스트 케이스)
- 탈퇴 순서(seq-09): withdrawn_email 기록 → app_user 삭제를 한 트랜잭션으로. (짝사랑 purge_targeting 단계는 2026-12-21 기능 제거로 없어졌다.)
- 앱에서 OTP를 저장·조회할 때는 반드시 email_digest()와 같은 규칙으로 해시한다(트리거가 같은 함수로 지운다).
- Django의 on_delete=SET_NULL도 UPDATE로 처리되므로 report 트리거가 그대로 동작한다.
