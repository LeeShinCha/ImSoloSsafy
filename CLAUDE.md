# 구현 에이전트 안내

- 작업 범위는 작업 지시서의 작업 블록 하나(T-xx)다. 블록의 산출물·완료 조건을 그대로 따른다.
- 테이블 정의는 `docs/design/sql/schema.sql`이 기준이다. 모델을 바꾸면 schema.sql도 같은 PR에서 바꾸고 `make schema-check`를 통과시킨다.
- FK의 on_delete는 DB에 그대로 만들어진다(ADR-013). 사용자 개인정보 FK는 CASCADE.
- 다른 모듈의 models를 import하지 않는다. 비동기 후속 작업은 `core.jobs.enqueue()`로 등록한다(signal 금지).
- 오류는 `core.errors.ApiError(code, message)`로 던지고 code는 `docs/error-codes.md`에 추가한다.
- API를 바꾸면 `make openapi`로 `docs/openapi.json`을 갱신한다.
- `front_*` 브랜치는 팀이 고르는 프론트 시안이다. 팀이 쓰기로 정했다고 사용자가 말하기 전에는 main으로 가는 PR을 만들거나 합치지 않는다. 이름은 `front_<프론트 느낌>_ver<번호>`로 짓는다 (README 19장).
- 끝내기 전에 `make lint test schema-check`를 돌린다.
