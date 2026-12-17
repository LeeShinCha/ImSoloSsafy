# 체험용 웹 화면

`Start-Demo.cmd`가 여는 화면이다. 앱 코드(`App.tsx`, `src/`)를 그대로 브라우저용으로 묶고, 휴대폰 기능이 필요한
모듈만 `stubs/`로 바꾼다. 출시하는 앱에는 들어가지 않는다.

`dist/`는 Node가 없는 팀원도 바로 실행할 수 있게 묶은 결과를 저장소에 둔 것이다. 앱 화면을 바꾸면 다시 만든다.

```bash
cd app/demo
npm install
npm run build
```
