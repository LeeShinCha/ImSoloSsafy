// 장면마다 다른 무대와 인물 컷 설명. 자리는 모두 그림 안의 % 다. 컷 그림 이름은 assets/em-c-<이름>.webp 다.

/**
 * near: 첫 컷이 바짝 다가가는 자리 [x, y, 배율] / lights: 깜박이는 불빛 [x, y, 지름] / stars: 반짝이는 자리
 * air: 떠다니는 것 / layer: 따로 움직이는 그림 [이름, 왼쪽, 위, 폭]
 */
export const SETS = [
  { stars: [[30, 57.5], [75, 41], [20, 45.5], [4.5, 38]], air: 'rise' },
  { near: [48, 62, 2.1], lights: [[25.6, 38.5, 17], [76.8, 46.5, 13]], stars: [[34.6, 40.4], [66.2, 40.4], [49, 45], [49.2, 65.4]], air: 'rise' },
  { near: [51, 76, 1.7], lights: [[21.4, 42, 17], [30.6, 49.4, 13]], stars: [[29, 70], [66.5, 69], [50, 88]], air: 'glint' },
  { near: [51, 67, 2], lights: [[73.2, 40.6, 17]], stars: [[54, 63], [68, 74]], air: 'mote' },
  { near: [49, 60, 1.8], lights: [[21.4, 47.8, 17], [77, 53.4, 13]], stars: [[31, 54], [48.6, 53], [69, 55], [38, 61]], air: 'leaf' },
  { near: [49, 52, 1.9], lights: [[17.4, 46.8, 18], [80.8, 55.6, 14]], stars: [[49, 33], [34, 62], [66, 48]], air: 'mote', layer: ['hand', 34, 40.4, 30] },
  { near: [51, 53, 2.2], lights: [[65, 8, 24], [47.5, 55.6, 9], [57.4, 56, 6]], stars: [[21, 22], [80, 36], [31, 72], [69, 77]], air: 'snow' },
  { near: [46, 61, 1.5], lights: [[81.6, 22, 15]], stars: [[16, 84], [92, 88]], air: 'mote' },
  { near: [46, 63, 1.9], lights: [[28.2, 13, 12], [71.8, 13, 12], [50, 25, 26]], stars: [[67, 69], [83, 63]], air: 'mote' },
  { near: [48, 57, 1.8], lights: [[9, 15.6, 12], [90.6, 15.6, 12], [17.6, 20.6, 8], [26.6, 20.6, 8], [73.4, 20.6, 8], [82, 20.6, 8]], stars: [[36.5, 38], [47.6, 41.8], [68.6, 38.4], [48.2, 63]], air: 'leaf' },
  { near: [51, 42, 1.7], lights: [[50, 43, 46]], air: 'mist' },
];

/**
 * 인물 컷: 말하는 사람(line), 물음 앞의 황후(ask), 고른 뒤(tell). echo 는 앞 선택이 되돌아온 답일 때.
 * 한 장면 안에서 같은 컷이 두 번 나오지 않는다.
 */
export const CAST = [
  { ask: 'q1', tell: { A: 'doc-ledger', B: 'eyes-ian', C: 'doc-journal' } },
  { line: { 황제: 'emperor' }, ask: 'q2', tell: { A: 'eyes-emperor', B: 'emperor-shade', C: 'leave' } },
  { line: { '시녀 마렌': 'maren' }, ask: 'q3', tell: { A: 'notary', B: 'lavender', C: 'doc-under' } },
  { line: { 이안: 'mask' }, ask: 'q4', tell: { A: 'eyes-mask', B: 'gaze', C: 'mask-smile' } },
  { line: { 근위대장: 'guard', 공증인: 'notary' }, extra: { B: 'maren-night' }, ask: 'q5', tell: { A: 'eyes-guard', B: 'maren-night', C: 'guard-bow' }, echo: { A: 'readers', B: 'maren-night', C: 'doc-flip' } },
  { line: { 이안: 'ian-moon' }, ask: 'q6', tell: { A: 'nod', B: 'eyes-moon', C: 'ian-smile' } },
  { line: { '시녀 마렌': 'maren-dawn' }, ask: 'q7', tell: { A: 'eyes-queen', B: 'doc-letters', C: 'doc-vow' } },
  { line: { 이안: 'ian-map' }, ask: 'q8', tell: { A: 'doc-contract', B: 'ian-near', C: 'doc-permit' }, echo: { A: 'hands', B: 'blush', C: 'ian-near' } },
  { line: { 의전관: 'usher' }, ask: 'q9', tell: { A: 'clerk', B: 'maren-tear', C: 'doc-crown' } },
  { line: { 이안: 'ian-dawn' }, ask: 'q10', tell: { A: 'vow', B: 'date', C: 'sail' } },
];
/** 눈매나 손만 비스듬한 띠로 보여 주는 컷 */
export const STRIPS = ['eyes-ian', 'eyes-emperor', 'eyes-mask', 'eyes-guard', 'eyes-moon', 'eyes-queen', 'readers', 'hands'];
/** 휴대폰처럼 좁은 화면에서 가운데로 와야 하는 자리(그림 폭의 %). 적지 않은 컷은 50 */
export const FOCUS = {
  q1: 62, q2: 57, q3: 47, q4: 55, q5: 47, q6: 54, q7: 57, q8: 57, q9: 54, q10: 46, leave: 54,
  emperor: 53, 'emperor-shade': 52, maren: 59, 'maren-dawn': 44, 'maren-night': 62, 'maren-tear': 55, lavender: 54, notary: 61, mask: 55, 'mask-smile': 52,
  guard: 62, 'guard-bow': 50, 'ian-moon': 53, 'ian-smile': 49, 'ian-near': 50, 'ian-dawn': 48, 'ian-map': 58, blush: 56, date: 55, usher: 62, clerk: 56, gaze: 40, nod: 55, vow: 34, sail: 52,
};
/** 앞 선택이 되돌아오는 장면이 돌아보는 장면 */
export const FROM = { 4: 2, 7: 5 };

export const ALT = {
  0: '달빛이 드는 궁의 창가에서 서로를 바라보는 붉은 머리의 황후와 검은 제복의 남자',
  1: '달이 뜬 성이 보이는 밤, 촛불 두 개 사이에 놓인 유리 왕관과 그 앞의 계약서 두 장',
  2: '장미가 감긴 높은 창 앞 책상, 촛불 옆에 놓인 작위 증서',
  3: '책장으로 둘러싸인 옛 집무실, 책더미 옆에 놓인 찢긴 종이 한 장',
  4: '창빛이 드는 무도회장, 촛불 사이에 선 물결무늬 가면과 바닥에 번지는 불빛',
  5: '어두운 복도, 촛불 사이에서 열두 시를 가리키는 금빛 시계',
  6: '보름달 아래 얼어붙은 정원의 장미 아치와 그 너머 바다에 정박한 배 두 척의 불빛',
  7: '창살 그림자가 비스듬히 드는 책상에 나란히 이어 붙인 문서 세 장과 장미',
  8: '둥근 창으로 해 뜨는 바다가 보이는 선실, 한 줄이 굵게 지워진 계약서와 열쇠',
  9: '촛대가 늘어선 식장, 붉은 방석 위에 놓인 유리 왕관',
  10: '분홍빛 구름 아래 잔잔한 새벽 바다에 떠 있는 돛단배',
  r1: '왕관을 쓴 황후와 제복 차림의 이안, 그 아래 두 이름과 두 인장이 나란히 놓인 협정서',
  r2: '무지개가 비치는 유리 왕관과 그 아래 나란히 웃는 두 사람',
  r3: '꽃 모자를 쓰고 활짝 웃는 황후, 바다를 가르는 배와 미소 짓는 이안',
  r4: '뒤집어 투표함이 된 유리 왕관과 그 위로 웃고 있는 다섯 사람',
  r5: '해 뜨는 바다와 떠나는 배를 바라보는 황후의 옆모습',
};
