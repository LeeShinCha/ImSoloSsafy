# 나는 쏠로싸피 설계 v3 — 구현점 1~4 통합 (2026-12-10)

기준: Notion "프로젝트 / 나는 쏠로 싸피" 통합 기획안 (2026-12-10). 이전 구현점 1 v2.1, 구현점 2 v1을 대체한다.

## 구성
- `나는쏠로싸피-설계v3-전체.pdf` : 아래 문서와 다이어그램 39종을 한 파일로 묶은 것 (79쪽, 넓은 ERD·시퀀스는 확대 쪽 포함)
- `기능명세서-v3.md` : Notion 대조표, 공통 규칙, 기능 F1~F4, API, 오류 코드, 설정값, 인수 테스트 대응, 남은 확인 사항
- `작업명세서-v3.md` : 작업 C·T1~T4·R (완료 기준 포함), 기존 구현(M6)에서 바뀌는 지점
- `sql/` : PostgreSQL 16 (89개 테이블)
  - `00_common.sql` 공통 20 · `10_impl1.sql` 27 · `20_impl2.sql` 13 · `30_impl3.sql` 18 (+U9~U11 구현 반영 5) · `40_impl4.sql` 11
  - `seed.sql` 가상 샘플, `smoke_test.sql` 27개 항목 검증 (끝에 ROLLBACK)
- `diagrams/*.mmd`, `diagrams/png/` (mermaid-cli 11.4.2, 원본 크기 PNG — 확대해서 보기)
  - 모듈: modules
  - 유스케이스: usecase-00-common, usecase-1 ~ 4
  - ERD: erd-00-common, erd-1 ~ 4
  - 클래스: class-models, class-services
  - 시퀀스: 구현점 1 seq-01 ~ 10 · 구현점 2 seq-11 ~ 16 · 구현점 3 seq-21 ~ 24 · 구현점 4 seq-31 ~ 33
  - 상태: state-case, state-intro, state-post

## 검증
```bash
createdb solossafy_v3
psql -v ON_ERROR_STOP=1 -d solossafy_v3 \
  -f sql/00_common.sql -f sql/10_impl1.sql -f sql/20_impl2.sql -f sql/30_impl3.sql -f sql/40_impl4.sql \
  -f sql/seed.sql -f sql/smoke_test.sql
# 마지막 줄 SMOKE TEST V3 PASSED
```
2026-12-10 PostgreSQL 16.15에서 27개 항목 통과 (12장 Q1~Q16 결정 반영 후 재검증).

repo의 `docs/design/v3/` 에 그대로 넣어 쓰는 것을 권장한다. 함수·트리거는 Django 마이그레이션 RunSQL로 옮긴다.
