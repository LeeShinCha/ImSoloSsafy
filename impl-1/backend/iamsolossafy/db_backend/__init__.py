"""PostgreSQL 백엔드 확장 (ADR-013).

Django 5.2는 FK를 `DEFERRABLE INITIALLY DEFERRED` + `ON DELETE` 없이 만든다(삭제 연쇄는 파이썬에서 처리).
이 프로젝트는 탈퇴 = 물리 삭제(ADR-010)를 DB가 보장해야 하고, 설계 schema.sql의 트리거·스모크 테스트가
DB 수준 CASCADE / SET NULL과 즉시 FK 검사에 기대므로, 모든 FK를 다음처럼 만든다.

- 모델의 on_delete를 DB의 ON DELETE로 그대로 옮긴다 (CASCADE, SET_NULL → SET NULL, 그 밖은 NO ACTION/RESTRICT)
- DEFERRABLE을 붙이지 않는다 (즉시 검사)
"""
