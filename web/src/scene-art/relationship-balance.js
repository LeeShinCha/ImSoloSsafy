// 1-10 연애 의존도 테스트: 내 달력의 빈칸
import { bob, circle, clip, dark, fade, g, glim, halo, line, move, oval, path, place, pop, rect, sway } from './kit.js';
import { person } from './people.js';
import * as P from './props.js';

// 한 사람의 한 달을 따라간다. 상대는 파란 옷이다.
const ME = { woman: true, hairStyle: 'bun', hairColor: '#5a3a3f', wear: 'cardigan', color: '#e9a9a0', color2: '#fff3df' };
const YOU = { hairStyle: 'comma', hairColor: '#3f3040', wear: 'shirt', color: '#86a8d4' };
const PINK = '#ee8fa3';
const BLUE = '#7f9cc4';
const WALL = { wall: '#f6e7dc', floor: '#d6a981' };
const skin = '#ffe4d4';
const HAND = (x, y, r, cloth, art = '', side = 1, tone = skin) => place(x, y, 1.1, r, line('M0,170 V50', cloth, 50), line('M0,60 V48', dark(cloth, 0.22), 51), rect(-13, 6, 26, 40, tone, 9), oval(0, 0, 22, 23, tone), art, [-14, -5, 5, 14].map((fx, i) => place(fx, -6, 1, (i - 1.5) * 7, rect(-4.8, [-22, -27, -26, -19][i], 9.6, 27, tone, 5))), place(-20 * side, 2, 1, -44 * side, rect(-5.6, -23, 11.2, 29, tone, 6)));
const PINCH = (x, y, r, cloth, art = '', tone = skin) => place(x, y, 1.1, r, line('M0,170 V50', cloth, 50), line('M0,60 V48', dark(cloth, 0.22), 51), rect(-13, 6, 26, 40, tone, 9), oval(0, 0, 23, 24, tone), place(10, -10, 1, 16, rect(-5, -22, 10, 28, tone, 5)), art, place(-12, -10, 1, 12, rect(-5.4, -26, 10.8, 32, tone, 5)), place(0, -14, 1, 4, rect(-5, -15, 10, 22, dark(tone, 0.04), 5)));
const wallCal = (x, y, w, h, marks, r = 0) => P.calendar(x, y, w, h, { marks, r });

const cover = () => [
  P.room({ ...WALL, horizon: 270 }), P.pane(80, 26, 640, 214, { sky: 'spring', view: [P.hills(210, ['#cfdcec', '#c0d5bd']), P.branch(120, 62, 1.3, 6), P.petals(6)], cols: 4, curtain: '#fbe3dc' }), rect(-10, 258, 820, 210, fade([[0, '#d9ab7f'], [1, '#b9835a']])), rect(-10, 252, 820, 12, '#ecc9a4'), P.beam(180, 60, 380, 380, -60, '#fff4cf', 0.45),
  P.calendar(400, 330, 330, 210, { marks: { 3: PINK, 9: BLUE, 13: PINK, 18: BLUE, 24: PINK }, r: -2 }), P.mug(178, 350, 2, '#8fae9f'), P.pen(622, 372, 1.8, 64, '#7d4767'), P.vase(690, 300, 1.2), [[250, 268], [600, 300]].map(([x, y]) => P.heart(x, y, 0)), pop(2.8, 474, 330, 0, P.spark(474, 326, 1.3, '#f0b64a')), P.vignette(),
];
const s1 = () => [ // 일하다 말고 휴대폰
  P.room({ wall: '#e9ecf0', floor: '#c99a70', horizon: 300 }), P.pane(70, 50, 190, 140, { sky: 'day', view: [P.city(70, 190, 200, 80, '#b9c8dc'), P.cloud(150, 86, 0.7)] }), wallCal(676, 120, 130, 104, { 5: PINK, 12: BLUE }), P.shelf(330, 90, 150, [P.books(346, 90), P.plant(446, 92, 0.42)]),
  person({ ...ME, at: [420, 172], s: 1.02, turn: 0.55, look: [3, 5], tilt: 5, brows: 'worry', mouth: 'small', right: { to: [92, 112], hand: 'fist', bend: -1, over: place(2, -16, 1, 8, P.phoneSide(1.3, 0, 0.6)) }, left: { to: [-68, 196], hand: 'rest' } }),
  P.table(400, 356, 860, '#c98f62', 120), P.laptopBack(262, 354, 0.98), P.mug(612, 354, 1.2, '#e58a9b'), [0, 1, 2].map(i => P.paper(700, 350 - i * 5, 110, 34, i * 2 - 2, { lines: i === 2 ? 2 : 0, corner: false })), pop(2, 590, 120, 0, P.bubble(560, 96, 60, 38, { tail: -1, art: P.dots(0, 0, 0.8) })), P.vignette(),
];
const s2 = () => [ // 토요일 칸
  rect(0, 0, 800, 450, '#ecd6bd'), P.halo(300, 160, 460, '#fff6e2', 0.7), wallCal(330, 226, 560, 380, { 1: PINK, 10: PINK, 16: BLUE, 23: PINK }), rect(516, 145, 73, 66, 'none', 5, { stroke: '#f0b64a', 'stroke-width': 6 }), glim(0.1, 0.7, 0.9, 0, rect(516, 145, 73, 66, '#ffe9a8', 5)), pop(2.6, 552, 178, 0, line('M544,170 q0,-12 9,-12 q10,0 10,9 q0,7 -9,11 v5', '#c99a35', 5), circle(554, 193, 3.4, '#c99a35')),
  bob(-10, 12, 0.9, 0, PINCH(664, 258, -34, '#e9a9a0', place(-14, -16, 1.5, 14, rect(-4, -40, 8, 74, '#7d4767', 3), path('M-4,-40 L0,-54 L4,-40Z', '#f0cf84')))), P.vignette(),
];
const s3 = () => [ // 취미 용품 가게
  P.room({ wall: '#dfe8e2', floor: '#c99a70', horizon: 350 }), rect(30, 30, 740, 310, '#c98f62', 10), rect(44, 44, 712, 282, '#eed9bd', 4), [134, 226].map(y => rect(44, y, 712, 12, '#c98f62')),
  [0, 1, 2, 3, 4, 5, 6, 7].map(i => place(90 + i * 88, 134, 1, 0, rect(-24, -60, 48, 60, ['#e58a9b', '#f0c26c', '#8fae9f', '#7f9cc4', '#b7a4d6', '#e2a07e', '#8fae9f', '#e58a9b'][i], 5), rect(-16, -46, 32, 20, '#fffaf0', 3), circle(0, -14, 6, '#fff6e6'))), [0, 1, 2, 3, 4, 5].map(i => i % 2 ? P.books(84 + i * 118, 226) : P.plant(96 + i * 118, 228, 0.5, '#7f9cc4')), P.dishes(120, 318, 4, 0.9), P.vase(690, 318, 0.9), P.pendant(210, 60, 0.6), P.pendant(590, 60, 0.6),
  sway(2, 1.6, 400, 430, 0, person({ ...ME, at: [400, 160], s: 1.06, tilt: -5, eyes: 'open', look: [3.6, 2], brows: 'worry', mouth: 'pout', chest: line('M-34,70 L30,262', '#a86a47', 6), left: { to: [-128, 128], hand: 'fist', bend: -1, over: place(-4, -22, 1, -8, rect(-28, -38, 56, 60, '#7f9cc4', 6), circle(0, -8, 17, '#fff6e6'), [0, 1, 2, 3, 4].map(i => circle(Math.cos(i * 1.256) * 9, -8 + Math.sin(i * 1.256) * 9, 4, ['#e24b5e', '#f0b64a', '#6fa04f', '#5f8fbf', '#b57b52'][i]))) }, right: { to: [128, 112], hand: 'fist', bend: -1, over: place(4, -22, 1, 8, rect(-28, -38, 56, 60, '#e58a9b', 6), circle(0, -8, 17, '#fff6e6'), [0, 1, 2, 3, 4].map(i => circle(Math.cos(i * 1.256) * 9, -8 + Math.sin(i * 1.256) * 9, 4, ['#e24b5e', '#f0b64a', '#6fa04f', '#5f8fbf', '#b57b52'][i]))) } })), pop(2.4, 508, 72, 0, P.bubble(480, 50, 74, 46, { tail: -1, art: place(0, 2, 0.5, 0, circle(0, -30, 20, '#86a8d4'), path('M-30,30 C-30,-6 30,-6 30,30Z', '#86a8d4')) })), P.vignette(),
];
const s4 = () => [ // 그림에 집중
  P.room({ ...WALL, horizon: 310 }), P.pane(60, 46, 200, 160, { sky: 'spring', view: P.tree(210, 260, 0.9), curtain: '#fbe3dc' }), P.shelf(560, 120, 180, [P.vase(596, 120, 0.7), P.books(640, 120), P.mug(716, 120, 0.8, BLUE, false)]), P.beam(60, 60, 200, 380, 140, '#fff4cf', 0.5),
  line('M500,420 L548,60 L610,420 M520,300 H596', '#a86a47', 9), place(548, 188, 1, 0, rect(-92, -106, 184, 212, '#d9c5b1', 4), rect(-86, -100, 172, 200, '#fffaf0', 3), clip(rect(-86, -100, 172, 200, '#fff'), rect(-86, -100, 172, 110, '#dff0f7'), path('M-86,10 C-40,-30 0,-20 40,4 C60,-10 80,-8 86,-4 V100 H-86Z', '#c0d5bd'), place(-10, 96, 0.74, 0, P.tree(0, 0, 1)), pop(3, -40, -60, 0, circle(-46, -66, 14, '#ffd98c')))),
  person({ ...ME, at: [330, 168], s: 1.04, wear: 'apron', color: '#e9a9a0', color2: '#f3e0c4', turn: 0.75, look: [4, 1], eyes: 'soft', mouth: 'smile', left: { to: [-34, 176], hand: 'rest' }, right: { to: [138, 74], hand: 'fist', wave: 5, over: place(0, 0, 1, 62, rect(-3, -46, 6, 52, '#b57b52', 2), path('M-4,-46 C-8,-60 0,-66 0,-70 C2,-62 8,-58 4,-46Z', PINK)) } }),
  P.table(180, 392, 420, '#c98f62', 70), place(150, 384, 1, 0, rect(-28, -9, 100, 13, '#3b3350', 5), rect(-28, -11, 100, 4, '#5b5272', 2)), place(306, 384, 1, 0, oval(0, 0, 46, 12, '#fff3df'), [[-24, -2, '#e24b5e'], [-8, -5, '#f0b64a'], [10, -5, '#6fa04f'], [26, -2, '#5f8fbf']].map(([x, y, c]) => oval(x, y, 7, 4, c))), P.vignette(),
];
const s5 = () => [ // 취소된 데이트
  P.room({ wall: '#e7e0ea', floor: '#b98a63', horizon: 306 }), wallCal(650, 126, 190, 146, { 6: PINK, 12: PINK, 20: BLUE }), rect(603, 119, 26, 25, '#fff', 0, { opacity: 0 }), line('M716,100 l24,18 M740,100 l-24,18', '#d8475a', 5), P.pane(70, 46, 170, 140, { sky: 'day', view: P.cloud(150, 96, 0.8), curtain: '#d8c6df' }), P.halo(400, 180, 260, '#fff6e2', 0.4),
  rect(100, 300, 24, 150, '#b57b52', 8), rect(110, 322, 620, 60, '#fdf4ea', 16), path('M220,318 H720 V460 H210Z', '#c3b2dc'), P.pillow(170, 304, 1.4, '#ffffff', -4), P.pillow(640, 296, 0, '#fff'),
  person({ ...ME, at: [400, 158], s: 1, wear: 'coat', color: '#c98f6b', tilt: -7, eyes: 'soft', look: [0, 6], brows: 'worry', mouth: 'sad', hat: '', left: { to: [-26, 178], hand: 'fist' }, right: { to: [26, 178], hand: 'fist' }, above: place(0, 172, 1, 0, P.phoneSide(1.3, 0, 0.5)) }), P.lap(400, 404, 1, '#6d5b7a'), oval(388, 332, 13, 11, skin), oval(414, 332, 13, 11, skin),
  place(560, 326, 1, 0, line('M-22,-34 C-22,-66 22,-66 22,-34', '#a8475a', 5), rect(-36, -36, 72, 50, '#d8475a', 9), rect(-36, -20, 72, 5, '#a8475a'), circle(0, -14, 5, '#f0cf84')), pop(2.6, 486, 128, 0, P.bubble(462, 104, 64, 40, { tail: -1, art: line('M-9,-7 L9,7 M9,-7 L-9,7', '#d8475a', 5) })), P.vignette('#3a2750', 0.34),
];
const menu = (r, c) => place(0, 0, 1, r, rect(-34, -46, 68, 92, c, 5), rect(-27, -38, 54, 26, '#fffaf0', 3), line('M-24,2 h48 M-24,14 h36 M-24,26 h44', '#fffaf0', 4));
const s6 = () => [ // 서로 다른 메뉴
  P.room({ wall: '#f3d9c4', floor: '#a8704c', horizon: 320 }), P.pane(300, 50, 200, 130, { sky: 'dusk', view: P.city(300, 180, 210, 90, '#b07a86', '#ffe3a1') }), P.pendant(180, 96, 0.8, '#5f8f83'), P.pendant(620, 96, 0.8, '#5f8f83'), P.shelf(50, 180, 150, [P.vase(90, 180, 0.7), P.plant(156, 182, 0.42)]), P.shelf(604, 180, 150, [P.books(622, 180), P.glass(710, 180, 0.9)]),
  person({ ...ME, at: [246, 178], s: 1, turn: 0.6, look: [3, 1], eyes: 'happy', mouth: 'talk', right: { to: [92, 168], hand: 'point', twist: -20 }, left: { to: [-30, 206] } }), person({ ...YOU, at: [560, 168], s: 1.02, turn: -0.6, look: [-3, 1], eyes: 'happy', mouth: 'grin', beat: 0.9, left: { to: [-92, 170], hand: 'point', twist: 20 }, right: { to: [40, 210] } }),
  P.table(400, 364, 640, '#b57b52', 110), place(352, 322, 1, -4, rect(-52, -40, 104, 70, '#e2725b', 5), rect(-46, -34, 92, 58, '#fffaf0', 3), circle(-22, -8, 15, '#f0c26c'), circle(-22, -8, 9, '#e2725b'), line('M4,-20 h32 M4,-8 h24 M4,4 h30', '#d8c4b4', 4)), place(462, 322, 1, 4, rect(-52, -40, 104, 70, '#5f8f83', 5), rect(-46, -34, 92, 58, '#fffaf0', 3), circle(22, -8, 15, '#dfe8ef'), circle(22, -8, 9, '#8fbf6a'), line('M-36,-20 h32 M-36,-8 h24 M-36,4 h30', '#d8c4b4', 4)), P.glass(200, 372, 1.1, '#cfe6ee'), P.glass(618, 372, 1.1, '#cfe6ee'),
  pop(2.4, 200, 60, 0, P.bubble(186, 40, 76, 52, { tail: 1, art: place(0, 12, 0.8, 0, P.bowl(0, 0, 1, '#fbf4ea', '#f0b64a', false)) })), pop(2.4, 600, 60, 1.2, P.bubble(572, 34, 76, 52, { tail: -1, art: g(circle(0, 0, 17, '#dfe8ef'), circle(-5, -3, 6, '#8fbf6a'), circle(6, 2, 6, '#e24b5e'), circle(0, 7, 5, '#f0c26c')) })), P.vignette(),
];
const s7 = () => [ // 짧은 답장
  P.room({ wall: '#59598c', floor: '#4b4268', horizon: 340, trim: '#6f6fa5' }), P.pane(80, 40, 230, 200, { sky: 'night', view: [P.moon(236, 96, 20), P.stars(18, 80, 40, 230, 160), P.city(80, 240, 240, 70, '#2b2f5e', '#ffe3a1')], frame: '#8a89bd', curtain: '#7472ab' }), P.halo(540, 240, 300, '#bfe0ff', 0.4),
  person({ ...ME, at: [330, 172], s: 1.08, turn: 0.95, look: [4, 2], tilt: 4, wear: 'pajama', color: '#b7bce4', color2: '#f7c3cf', eyes: 'open', brows: 'worry', mouth: 'small', right: { to: [150, 112], hand: 'fist', elbow: [84, 178] }, left: { to: [-30, 214] } }), sway(1.4, 2, 566, 420, 0, P.phone(566, 230, 1.5, 7, [P.chat([[1, 0.8, 2], [1, 0.6]], { y: -56 }), pop(2.8, -14, 8, 0, P.chat([[0, 0.34]], { y: 2 })), glim(0.1, 0.7, 0.8, 0, line('M-34,58 h50', '#c3b3c4', 4))], { screen: '#e8eefb' })), oval(494, 262, 17, 24, skin), P.vignette('#15163a', 0.5),
];
const FRIEND1 = { hairStyle: 'perm', hairColor: '#4a3340', wear: 'hoodie', color: '#8fae9f' };
const FRIEND2 = { woman: true, hairStyle: 'wave', hairColor: '#a4714c', wear: 'tee', color: '#f0c26c', skin: '#fcd6bd' };
const s8 = () => [ // 친구들과
  P.room({ wall: '#f1dfc9', floor: '#b98a63', horizon: 330 }), P.pane(60, 40, 220, 170, { sky: 'day', view: [P.tree(200, 270, 1), P.cloud(110, 80, 0.7)] }), P.pendant(400, 80, 0.8), P.pendant(600, 66, 0.7), P.shelf(560, 180, 190, [P.mug(590, 180, 0.9, '#e58a9b', false), P.mug(630, 180, 0.9, BLUE, false), P.plant(690, 182, 0.5), P.books(722, 180, [PINK, BLUE])]),
  person({ ...FRIEND1, at: [180, 190], s: 0.96, turn: 0.5, eyes: 'happy', mouth: 'grin', right: { to: [30, 200] } }), person({ ...FRIEND2, at: [620, 190], s: 0.96, turn: -0.5, eyes: 'happy', mouth: 'talk', beat: 1, left: { to: [-96, 60], hand: 'open', bend: -1, wave: 8 } }), person({ ...ME, at: [400, 166], s: 1.02, eyes: 'happy', mouth: 'grin', blush: 0.7, tilt: 5, beat: 0.5, left: { to: [-34, 194] }, right: { to: [36, 190], hand: 'open' } }),
  P.table(400, 362, 700, '#c98f62', 110), P.mug(176, 372, 1.3, '#8fae9f'), P.mug(560, 372, 1.3, '#f0c26c'), P.cake(640, 384, 0.62, false), place(366, 372, 1, -6, rect(-62, -30, 124, 44, '#7d4767', 5), path('M-56,-34 L0,-28 L56,-34 V6 L0,12 L-56,6Z', '#fffaf0'), line('M0,-28 V12', '#d8c4b4', 3), [0, 1, 2].map(i => line(`M-46,${-24 + i * 10} h34`, '#dccbbf', 3)), P.heart(28, -6, 0.9), line('M44,-30 V24', '#e2725b', 4)), P.vignette(),
];
const s9 = () => [ // 말을 삼키는 순간
  P.room({ wall: '#dfe3e6', floor: '#b98a63', horizon: 320 }), P.pane(310, 46, 180, 130, { sky: 'rain', view: P.rain(310, 46, 180, 130, 14) }), P.plant(70, 330, 1.1), P.lamp(730, 330, 1.2, '#f6d79a', 0.6),
  person({ ...YOU, at: [586, 168], s: 1.02, turn: -0.7, look: [-3, 0], eyes: 'open', brows: 'up', mouth: 'talk', left: { to: [-88, 136], hand: 'open', bend: -1, wave: 6 }, right: { to: [40, 212] } }), person({ ...ME, at: [220, 176], s: 1.04, turn: 0.45, look: [2, 6], eyes: 'soft', brows: 'worry', mouth: 'flat', sweat: true, beat: 1, right: { to: [30, 192], hand: 'fist' }, left: { to: [-20, 206], hand: 'fist' } }),
  P.table(400, 372, 680, '#a86a47', 100), P.mug(300, 378, 1.3, '#e58a9b', false), P.mug(510, 378, 1.3, BLUE, false), P.bubble(452, 58, 84, 50, { tail: 1, lines: 2 }), glim(0.05, 0.75, 1.3, 0, el('M288,70 H352 Q366,70 366,84 V104 Q366,118 352,118 H322 l-28,16 l8,-16 H288 Q274,118 274,104 V84 Q274,70 288,70Z')), pop(2.6, 320, 94, 0, P.dots(320, 94, 0.9)), P.vignette('#2d2a50', 0.34),
];
function el(d) { return path(d, '#ffffff', { stroke: '#c3b3c4', 'stroke-width': 3, 'stroke-dasharray': '7 7', 'fill-opacity': 0.7 }); }
const s10 = () => [ // 이불 속
  P.room({ wall: '#4d4d80', floor: '#3f3860', horizon: 230, trim: '#62629a' }), P.pane(570, 30, 160, 130, { sky: 'night', view: [P.moon(680, 78, 16), P.stars(12, 570, 30, 160, 100)], frame: '#8a89bd' }), place(270, 226, 3.6, -5, P.pillow(0, 0, 1.25, '#dcdcf3')), P.halo(420, 250, 300, '#cfe6ff', 0.55),
  place(300, 216, 1.16, -20, person({ ...ME, hairStyle: 'long', at: [0, 0], s: 1, turn: 0.6, look: [3.4, 4], eyes: 'soft', mouth: 'smile', blush: 0.9, wear: 'pajama', color: '#d5c3ea', color2: '#f7c3cf' })), path('M150,330 C240,276 340,300 410,316 C560,300 700,290 810,320 V460 H120 C120,400 130,350 150,330Z', '#8f8fcb'), line('M156,340 C240,290 340,312 410,328 C560,312 700,302 806,330', '#b9b9e6', 13), line('M300,370 C320,400 316,430 310,450 M600,350 C610,390 604,420 596,450', '#7a7ab6', 4), [[220, 400], [420, 390], [520, 430], [700, 390], [360, 440]].map(([x, y]) => P.spark(x, y, 0.8, '#b9b9e6')),
  sway(1.5, 2.2, 520, 330, 0, P.phone(508, 228, 1.16, 14, [P.chat([[0, 0.86, 2]], { y: -50 }), pop(2.6, 0, -8, 0, P.heart(-16, -2, 1.2)), glim(0.2, 1, 1, 0.4, P.chat([[0, 0.72, 2]], { y: 16, other: '#ffdfe5' }))], { screen: '#f4f7ff' })), oval(464, 296, 15, 21, skin), oval(556, 306, 14, 22, skin), P.vignette('#15163a', 0.5),
];
const s11 = () => [ // 겹친 스티커
  rect(0, 0, 800, 450, '#d9b893'), P.halo(300, 180, 460, '#fff0d4', 0.7), wallCal(330, 226, 580, 390, { 2: PINK, 8: BLUE, 19: PINK, 25: BLUE }), g(rect(330, 212, 78, 76, 'none', 5, { stroke: '#f0b64a', 'stroke-width': 6 })), place(362, 246, 1, 0, flower(BLUE, 1.5)), sway(12, 1, 420, 270, 0, place(392, 246, 1, 14, flower(PINK, 1.6), path('M10,20 Q26,16 24,0 Q14,4 10,20Z', '#fffaf0'))), bob(8, 8, 1, 0, PINCH(476, 306, -40, '#e9a9a0')), P.vignette(),
];
function flower(color, s) { return place(0, 0, s, 0, [0, 1, 2, 3, 4].map(k => circle(Math.cos(k * 1.256 - 1.57) * 11, Math.sin(k * 1.256 - 1.57) * 11, 9, color)), circle(0, 0, 6, '#fff1c4')); }
const s12 = () => [ // 장바구니와 채팅방
  P.room({ wall: '#efe3ea', floor: '#c99a70', horizon: 310 }), P.pane(600, 46, 150, 130, { sky: 'dusk', view: P.cloud(660, 90, 0.7, '#ffe3d3') }), P.lamp(90, 322, 1.2), P.shelf(300, 74, 190, [P.books(320, 74, undefined, 30), P.plant(450, 76, 0.36)]),
  person({ ...ME, at: [400, 178], s: 0.98, look: [3, 5], tilt: 6, eyes: 'soft', mouth: 'flat', brows: 'flat', left: { to: [-62, 196], elbow: [-96, 170], hand: 'rest' }, right: { to: [22, 54], hand: 'fist', elbow: [86, 152] } }), P.table(400, 366, 860, '#c98f62', 110),
  P.laptop(226, 372, 1.16, [rect(0, 0, 200, 22, '#ee8fa3'), P.heart(16, 13, 0.6, '#fff'), line('M160,6 h6 l5,9 h12 l3,-7 h-16', '#fff', 2.6), [0, 1].map(i => g(rect(12, 32 + i * 32, 26, 24, ['#8fae9f', '#f0c26c'][i], 4), line(`M48,${40 + i * 32} h70`, '#cfd8e6', 5), line(`M48,${50 + i * 32} h40`, '#e3e8f0', 5), rect(168, 36 + i * 32, 16, 16, '#fff', 4, { stroke: '#ee8fa3', 'stroke-width': 3 }), line(`M171,${44 + i * 32} l4,5 l7,-9`, '#ee8fa3', 3))), glim(0.45, 1, 0.8, 0, rect(118, 96, 72, 18, '#e2725b', 6))]),
  P.phone(584, 316, 0.98, 6, [P.chat([[1, 0.86, 2], [1, 0.62]], { y: -54 }), P.chat([[0, 0.52, 1, P.dots(0, 0, 0.62)]], { y: 6 })], { screen: '#e8eefb' }), P.vignette(),
];

const r1 = () => [ // 내 리듬
  P.room({ ...WALL, horizon: 330 }), P.pane(60, 46, 190, 170, { sky: 'spring', view: P.tree(200, 270, 0.95), curtain: '#fbe3dc' }), wallCal(596, 164, 280, 220, { 1: PINK, 4: '#f0c26c', 8: '#8fae9f', 11: PINK, 14: '#f0c26c', 17: '#8fae9f', 20: PINK, 23: '#f0c26c', 26: '#8fae9f' }), P.beam(60, 60, 190, 380, 160, '#fff4cf', 0.5),
  person({ ...ME, at: [350, 156], s: 1.08, eyes: 'closed', mouth: 'smile', blush: 0.7, tilt: -4, left: { to: [-14, 122], hand: 'fist' }, right: { to: [20, 122], hand: 'fist', over: place(-18, -4, 1.5, 0, P.mug(0, 14, 1, '#8fae9f')) } }), P.table(330, 392, 520, '#c98f62', 70), place(214, 384, 1, 0, rect(-40, -8, 80, 12, '#7d4767', 3), rect(-34, -20, 76, 12, '#7f9cc4', 3)), P.plant(520, 386, 0.7), P.vignette(),
];
const r2 = () => [ // 둘 사이 조율
  P.room({ wall: '#eee5dc', floor: '#c99a70', horizon: 330 }), P.halo(400, 180, 340, '#fff6e2', 0.7), wallCal(400, 196, 300, 250, { 1: PINK, 3: BLUE, 6: 'heart', 9: PINK, 12: BLUE, 13: 'heart', 15: BLUE, 18: PINK, 20: 'heart', 23: PINK, 25: BLUE }), P.shelf(30, 110, 130, [P.plant(60, 112, 0.44), P.books(100, 110)]), P.lamp(740, 336, 1.2),
  person({ ...ME, at: [168, 176], s: 1.08, turn: 0.7, look: [4, 1], eyes: 'open', mouth: 'talk', right: { to: [112, 92], hand: 'point', bend: -1, wave: 4 }, left: { to: [-20, 210] } }), person({ ...YOU, at: [640, 168], s: 1.1, turn: -0.7, look: [-4, 1], eyes: 'happy', mouth: 'smile', beat: 1, left: { to: [-108, 116], hand: 'fist', bend: -1, over: place(0, -22, 1, 0, flower(BLUE, 1.1)) }, right: { to: [30, 214] } }), P.vignette(),
];
const r3 = () => [ // 벤치
  P.sky('dusk'), P.cloud(160, 80, 0.9, '#ffe3d3'), P.hills(270, ['#d99a94', '#c58f8f']), P.tree(110, 350, 1.9, '#f7b3c6'), P.tree(720, 350, 1.7, '#f9c2cf', 9), rect(0, 340, 800, 120, fade([[0, '#b9bd8f'], [1, '#97a274']])), P.halo(400, 200, 300, '#ffe3a1', 0.5),
  rect(180, 226, 440, 20, '#a86a47', 6), rect(180, 262, 440, 20, '#a86a47', 6), rect(200, 210, 14, 220, '#7a4a35', 4), rect(586, 210, 14, 220, '#7a4a35', 4),
  person({ ...YOU, at: [462, 148], s: 0.96, tilt: -8, eyes: 'closed', mouth: 'smile', left: { to: [-30, 190] }, right: { to: [40, 196] } }), person({ ...ME, at: [346, 168], s: 0.92, tilt: 16, eyes: 'closed', mouth: 'smile', blush: 0.9, beat: 0.6, right: { to: [30, 186], hand: 'rest' }, left: { to: [-14, 196] } }), P.lap(464, 384, 1, '#5a5670'), P.lap(346, 388, 0.94, '#c98fa0'), rect(170, 402, 0, 0, '#fff'),
  wallCal(404, 352, 92, 66, { 4: 'heart', 9: PINK, 16: BLUE }, -3), P.petals(14), P.vignette('#5a2a4a', 0.3),
];
const r4 = () => [ // 마음 확인
  P.room({ wall: '#f0c9b5', floor: '#a8704c', horizon: 336 }), P.pane(70, 36, 380, 230, { sky: 'sunset', view: [circle(300, 200, 36, '#ffe7b0'), P.halo(300, 200, 120, '#ffe0a0', 0.7), P.city(70, 266, 390, 80, '#8f5a7a', '#ffe3a1'), P.cloud(150, 90, 0.8, '#ffc9b0')], cols: 3, frame: '#fff0dc' }), P.halo(300, 220, 400, '#ffb27a', 0.35), wallCal(660, 150, 180, 150, { 10: 'heart', 19: 'heart' }),
  person({ ...ME, at: [436, 164], s: 1.1, hairStyle: 'long', turn: -0.3, eyes: 'happy', mouth: 'smile', blush: 1, look: [0, 4], tilt: -5, left: { to: [-18, 150], hand: 'fist' }, right: { to: [18, 150], hand: 'fist' }, above: [place(0, 138, 1, 0, P.phoneSide(1.35, 0, 0.7)), oval(-17, 160, 10, 13, skin), oval(17, 160, 10, 13, skin)] }), [[540, 200], [566, 150], [530, 110]].map(([x, y], i) => pop(2.4, x, y, i * 0.7, P.heart(x, y, 1 + i * 0.2))), P.vignette('#5a2a3a', 0.34),
];

export default Object.fromEntries([
  ['00', cover], ['01', s1], ['02', s2], ['03', s3], ['04', s4], ['05', s5], ['06', s6], ['07', s7], ['08', s8], ['09', s9], ['10', s10], ['11', s11], ['12', s12], ['r1', r1], ['r2', r2], ['r3', r3], ['r4', r4],
].map(([key, scene]) => [`relationship-balance-${key}`, scene]));
export { HAND, PINCH };
