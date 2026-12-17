# ADR-013 FK의 ON DELETE를 DB에 그대로 만든다 (Django 자체 DB 백엔드)

상태: 제안 (2026-11-30, 구현점 1 M0)

## 맥락

설계 v2.1 schema.sql은 탈퇴를 DB 수준 `ON DELETE CASCADE / SET NULL`과 트리거로 처리한다 (ADR-010).
Django 5.2는 FK를 `DEFERRABLE INITIALLY DEFERRED`로, `ON DELETE` 없이 만들고 연쇄 삭제를 파이썬에서 한다.
이대로 두면 (1) 원시 SQL이나 운영 콘솔에서 `DELETE FROM app_user`를 하면 FK 오류가 나거나, 트리거 기반 파기(신고 원문 삭제)가 Django를 거칠 때만 동작하고,
(2) schema.sql의 smoke_test.sql(즉시 FK 검사에 기댐)이 Django DB에서 실패한다.
Django 6.0의 `db_on_delete`가 같은 문제를 풀지만, ADR-001은 Django 5.x(5.2 LTS)를 정했다.

## 결정

`iamsolossafy.db_backend`(PostgreSQL 백엔드 확장)를 `DATABASES.ENGINE`으로 쓴다. 이 백엔드는 FK를 만들 때

- 모델의 `on_delete`를 DB `ON DELETE`로 옮긴다: CASCADE → CASCADE, SET_NULL → SET NULL, RESTRICT → RESTRICT, 그 밖(PROTECT 등) → NO ACTION
- `DEFERRABLE`을 붙이지 않는다 (즉시 검사)
- `on_delete`만 바뀐 AlterField에서도 FK를 다시 만든다

## 규칙

- FK의 `on_delete`는 schema.sql과 같게 정한다. 개인정보 테이블의 사용자 FK는 CASCADE (ADR-002).
- `core/tests/test_db_rules.py`가 모든 FK의 DB 동작이 모델과 같은지 검사한다.
- `make schema-check`(CI 포함)가 schema.sql DB와 Django DB를 비교하고 seed.sql·smoke_test.sql을 Django DB에서 돌린다. 설계를 바꾸면 schema.sql도 같은 PR에서 바꾼다.

## 검토한 대안

- Django 6.0으로 올리고 `db_on_delete` 사용: ADR-001(5.x LTS)과 어긋나고, 6.0 지원 종료(2027-04)가 수료 전일 수 있다.
- 마이그레이션마다 RunSQL로 FK를 다시 만들기: 필드가 바뀔 때마다 놓치기 쉽다.
- DB 수준 연쇄를 포기하고 파이썬 연쇄만 사용: schema.sql 트리거·스모크 테스트와 어긋나고, 콘솔 삭제 시 PII가 남을 수 있다.

## 다시 볼 조건

Django 6.x LTS(6.2, 2027-04 예정)로 올릴 때 `db_on_delete`로 바꾸고 이 백엔드를 없앤다.
