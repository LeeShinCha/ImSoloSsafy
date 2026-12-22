# 서비스 3(시시비비) 화면이 든 체험

PR #17 뒤로는 `app/demo/dist`에도 시시비비·커플 화면이 있지만, '내 행동 돌아보기' 수정(`self_ground_idx`)은 들어 있지 않다.
`app/demo`는 다른 팀원 담당이라 지금은 건드리지 않고, 여기에 따로 묶은 화면(`dist/`)과 실행 파일(`backend/scripts/demo_cases.py`)을 둔다.
**나중에 `app/demo`에 통합하고 이 폴더와 `demo_cases.py`는 지운다.**

## 실행

PostgreSQL을 켠 뒤 `backend/`에서:

```bash
uv run python scripts/demo_cases.py                      # 가짜 AI (비용 없음)
uv run python scripts/demo_cases.py --live               # 실제 Claude Haiku (사연 1건에 약 $0.01)
uv run python scripts/demo_cases.py --no-browser --port 8141
```

- 열리는 주소는 `/web/`(구현점 1 웹 화면)일 수 있다. 앱 화면은 `http://127.0.0.1:8027/`.
- `--live`는 `ANTHROPIC_API_KEY` 환경 변수가 있어야 한다(Windows는 사용자 환경 변수도 읽는다).
- 가짜 AI의 결과는 입력과 상관없이 늘 같은 예시 글이다.
- DB는 `demo.py`와 같은 `solossafy_demo`다. 회원이 없으면 24명을 새로 만든다. 발표용 가상 회원 20명은
  `uv run python scripts/seed_dummy_users.py --demo`로 넣는다.
- `--reset`은 데모 DB를 통째로 지운다.

## 다시 만들기

앱 화면을 바꿨으면 커밋한 뒤 저장소 맨 위에서:

```bash
python demo-cases/build.py
```

`build.py`가 하는 일:

1. `git worktree add --detach <임시 폴더> HEAD`
2. 임시 폴더의 `app/demo`에서 `npm ci`
3. `npx vite build --config ../../demo-cases/vite.config.mjs --outDir <임시 출력> --emptyOutDir`
4. 결과를 `demo-cases/dist`로 복사하고 임시 폴더를 지운다

`vite.config.mjs`는 `app/demo/vite.config.js`를 그대로 쓰되 `app/tsconfig.json`만 읽지 않는다
(그 파일이 상속하는 패키지가 `app/node_modules`에만 있어서).

`alert.js`는 브라우저용 확인 창이다. `react-native-web`의 `Alert`는 아무 일도 하지 않아서, 이것이 없으면 커플 답 제출·연결
끊기·삭제처럼 확인을 거치는 버튼이 반응하지 않는다. `app/demo`에 통합할 때 같이 옮긴다.

AI 단계는 `demo.py`가 같이 띄우는 워커가 처리한다(`JOBS_EAGER=off`). 개발 기본값이면 판정이 끝날 때까지 답변 화면이 멈춘다.
