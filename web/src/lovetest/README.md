# 연애테스트 6종

요청서 1-6 ~ 1-11. 목록 → 예고편 → 장면 재생 → 멈추고 질문 → 선택 → 장면에 반응 → 다음 장면 → 결과. 가입용 사랑의 언어 설문과는 따로 돌아가며 서버에 아무것도 보내지 않는다.

## 연결

바깥에서는 `index.js` 하나만 부른다.

```js
import { LOVETESTS, lovetestProgress, openLovetest } from './lovetest/index.js';

// 카드 6개: { id, title, lead(한 줄), length('8문항 · 2분'), group('가볍게 테스트' | '이야기 속으로'), cover: { src, alt } }
LOVETESTS.map(t => ({ ...t, progress: lovetestProgress(t.id) })); // { state: 'new' | 'doing' | 'done', label }

// 주소 예: #lovetest/marriage. 없는 id 면 아무것도 그리지 않고 false 를 돌려준다.
lovetest: ([id]) => {
  if (!openLovetest(app, id, { onExit: () => { location.hash = 'home'; } })) location.replace('#home');
},
```

- `lovetest` 주소를 `main.js`의 `SECTION`에도 넣어야 메뉴 강조가 맞는다.
- **`build.mjs`를 한 줄 고쳐야 한다.** 지금은 `assets/`의 파일만 복사해서 `assets/lovetest/` 폴더가 생기면 `EISDIR`로 멈춘다. 마지막 `for` 문을 아래로 바꾸고 `node:fs`에서 `cpSync`를 가져온다(`readdirSync`는 뺀다).

  ```js
  cpSync(`${here}assets`, `${here}dist/assets`, { recursive: true });
  ```

## 그림

`web/assets/lovetest/`에 둔다. 표지 `<id>-00.webp`, 장면 `<id>-01.webp`부터, 결과 `<id>-r1.webp`부터. 모두 91장이다(표지 6, 장면 58, 결과 27).
무엇을 그릴지는 `data/<id>.js`의 `picture(ID, 번호, '설명')`에 적었고, 같은 글이 화면 낭독용 설명(alt)이 된다. 그림이 다르게 나오면 설명도 맞춰 고친다.

```bash
node web/preview/art-list.mjs   # 이름과 설명 91줄
```

- 화면에서는 가로로 넓게 잘린다(PC 약 860×310, 휴대폰 이야기 장면 약 358×160). 얼굴과 중요한 물건은 가운데에서 조금 위에 둔다. 남길 곳을 바꾸려면 `picture(…, '설명', '50% 40%')`처럼 넷째 값을 준다.
- 결과 순서: 첫인상 햇살·관찰·유머·직진, 집사 밀착·공간·준비·놀이, 의존도 낮은 점수부터, 이야기는 엔딩 1~5.
- 움짤은 움직이는 webp 를 같은 이름으로 두고, `art.js`의 `MOVING`에 이름을 적고, 멈춘 그림 `<이름>-still.webp`를 함께 둔다. 멈추기 단추와 움직임 줄이기 설정이 이 그림을 쓴다.
- 그림이 없거나 받는 중이면 `backdrop.js`가 장면마다 다르게 그린 배경이 보인다. 이때 콘솔에 404가 남는 것은 정상이다.
- (선택) 앞쪽에 겹칠 투명 그림은 `<이름>-front.webp`로 두고 `art.js`의 `FRONT`에 이름을 적는다. 어울리는 열 장면은 `art-list.mjs` 끝에 나온다.

## 연출

`motion.js`가 장면마다 배경, 움직임, 카메라, 멈추는 순간을 정한다. 58장면 표는 [MOTION.md](MOTION.md).

- 장면이 2~4.6초 움직인 뒤 멈추고 질문이 나온다. 화면을 누르면 바로 나온다. 이미 답한 장면으로 돌아오면 기다리지 않는다.
- 고르면 카메라가 이어서 움직이고 성향에 맞는 표시가 뜬다. 연애 의존도는 답을 평가하는 것처럼 보이지 않게 질문마다 표시를 바꾼다.
- 작품마다 전환이 다르다: 첫인상 쪽지 펼침, 집사 툭 밀기, 의존도 달력 넘김, 결혼 영화 전환, 황후 막과 두루마리, 사내연애 화면 밀기와 답장.
- 움직임 줄이기 설정이나 ‘멈추기’에서는 움직임 없이 바로 질문이 나온다. 화면 밖이거나 다른 탭이면 멈춘다.

## 파일

| 파일 | 하는 일 |
|---|---|
| `data/*.js` | 작품별 도입부, 장면, 선택지, 반응, 변형, 결과 문구 |
| `works.js` | 작품 차례와 카드 자료 |
| `logic.js` | 분기, 채점, 기록 되살리기, 자료 점검(`problems`) |
| `results.js` | 고른 답으로 결과 글과 공유 문구 만들기 |
| `motion.js` `backdrop.js` `stage.css` | 장면별 연출표, 그림이 없을 때의 배경, 움직임 |
| `index.js` `scene.js` `props.js` `card.js` `lovetest.css` | 화면, 장면 재생, 작품별 소품과 반응 표시, 결과 그림 저장 |

이야기 자료의 `after: 3, variants: { A: { lines, option } }`는 3장에서 A를 골랐을 때 대사를 더하고 A 선택지를 `option`으로 바꾼다는 뜻이다. 문구는 글자 또는 시점별 `{ W, M }`.

## 요청서에 없어 정한 것

- 여자 주인공이 시점 1, 남자 주인공이 시점 2. 이름은 결혼 서연·도윤, 사내연애 지안·하준, 황후 편의 시녀는 마렌.
- 이름 칸은 첫인상·결혼·사내연애에만 두었다. 비우면 ‘나’. 공유 문구와 저장 그림에는 넣지 않는다.
- 연애 의존도의 반응은 ‘거의 없다·가끔’과 ‘자주·거의 항상’ 두 갈래의 달력 메모다. 답을 좋거나 나쁘게 말하지 않으려고 줄였다.
- ‘다른 선택 해보기’는 엔딩 1~4면 6장, 엔딩 5면 10장부터 다시 한다.
- 첫인상·집사에서 여덟 번 모두 같은 성향이면 2위가 없어 전용 문구를 쓴다.
- 앞으로 돌아가 다른 답을 고르면 그 뒤 답은 지워진다(요청서 5절). 같은 답을 다시 고르면 남는다.
- 시점을 바꾸면 처음부터 시작한다.
- 버튼 순서는 정해진 규칙으로 장면마다 바꾼다. 0~3점 응답만 순서를 그대로 둔다.

## 확인

```bash
node --test web/src/lovetest/logic.test.js
node web/preview/serve.mjs   # http://127.0.0.1:8031/web/preview/
```
