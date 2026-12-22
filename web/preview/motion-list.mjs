// 장면별 연출표를 만든다: node web/preview/motion-list.mjs > web/src/lovetest/MOTION.md
import { MOTION } from '../src/lovetest/motion.js';
import { WORKS } from '../src/lovetest/works.js';

const FX = {
  petals: '벚꽃잎', leaves: '낙엽', snow: '눈', rain: '비', steam: '김', bubbles: '비눗방울', fireflies: '떠다니는 불빛', zzz: '잠든 숨소리',
  sparkle: '반짝임', stars: '별빛', bokeh: '흐린 거리 불빛', cityglow: '창문 불빛', dust: '빛 먼지', sunbeam: '햇살', moon: '달빛', shadow: '지나가는 그림자',
  dash: '질주하는 선', clock: '도는 초침', paint: '번지는 물감', typing: '입력 중 점', fog: '안개', breeze: '선풍기 바람', candle: '촛불', torch: '횃불',
  waves: '물결', banners: '나부끼는 깃발', floors: '지나가는 층 불빛', code: '흐르는 코드', alarm: '경고등', traffic: '차 불빛', keys: '튀는 자판 글자', tail: '고양이 꼬리',
};
const CAM = { push: '다가가기', pullOut: '물러나기', panRight: '오른쪽으로', panLeft: '왼쪽으로', tiltDown: '아래로', tiltUp: '위로', swing: '흔들기', drift: '비스듬히', focus: '초점 맞추기' };
const BEAT = {
  glint: '반짝', door: '문이 열리며 빛', spotlight: '조명이 모임', ripple: '물결 원', knock: '똑똑', write: '밑줄', flash: '플래시', lightsoff: '불이 꺼짐', lightson: '불이 켜짐',
  paw: '발도장', thud: '쿵', eyes: '두 눈', bell: '딩동', flutter: '푸드덕', flip: '달력 넘김', notify: '알림', strike: '취소선', link: '이어지는 빛', join: '종이가 맞춰짐',
};
console.log('# 장면별 연출표\n\n`motion.js`에서 만든 표다. 고친 뒤 `node web/preview/motion-list.mjs > web/src/lovetest/MOTION.md`로 다시 만든다.\n이어지는 장면끼리 배경·움직임·카메라·멈추는 순간이 모두 다른지는 `logic.test.js`가 검사한다.');
for (const work of Object.values(WORKS)) {
  console.log(`\n## ${work.title}\n\n| 장면 | 보이는 것 | 움직임 | 카메라 | 멈추는 순간 |\n|---|---|---|---|---|`);
  MOTION[work.id].scenes.forEach((s, i) => console.log(`| ${i + 1} | ${s.about} | ${FX[s.fx]} | ${CAM[s.cam]} | ${BEAT[s.beat]} |`));
}
