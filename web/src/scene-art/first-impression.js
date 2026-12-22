// 1-6 첫인상 테스트: 애정촌 한옥에서 보내는 첫날
import { bob, circle, clip, dark, el, fade, g, glim, halo, light, line, move, oval, path, place, pop, rect, sway } from './kit.js';
import { person, shape } from './people.js';
import * as P from './props.js';

// 이 테스트에 되풀이해서 나오는 사람들
const JI = { woman: true, hairStyle: 'long', hairColor: '#4d3038', wear: 'knit', color: '#f0a7a0' };
const MIN = { hairStyle: 'comma', hairColor: '#45323c', wear: 'shirt', color: '#8fb0d8' };
const SO = { woman: true, hairStyle: 'bob', hairColor: '#8a5a3c', wear: 'cardigan', color: '#8bbf9f' };
const HO = { hairStyle: 'perm', hairColor: '#4a3340', wear: 'hoodie', color: '#e9b45f' };
const YU = { woman: true, hairStyle: 'pony', hairColor: '#5b3a3a', wear: 'tee', color: '#fff1d6', sleeve: '#b7a4d6' };
const TAE = { hairStyle: 'neat', hairColor: '#3b2c38', wear: 'knit', color: '#7f8fc4' };

const wallHanok = (lit = '#ffe9bd', wall = '#f3dfc4') => g(P.room({ wall, floor: '#c98f62', horizon: 306, trim: '#8c5a41' }), P.lintel(0, 40));
const badge = (color = '#fffdf6') => g(rect(14, 118, 30, 19, color, 3), rect(14, 118, 30, 6, '#e2725b', 3), line('M20,130 h18', '#c3b3c4', 2.4));

const cover = () => [
  P.room({ wall: '#e9c9a4', floor: '#a86a47', horizon: 330, trim: '#8c5a41' }), P.sky('dusk', 0, 0, 800, 200),
  rect(0, 0, 800, 330, '#5c3b46', 0, { opacity: 0.55 }),
  // 불 켜진 거실
  rect(250, 70, 420, 260, '#ffdf9f'), P.halo(460, 190, 260, '#ffc66b', 0.55),
  shape({ at: [330, 175], s: 0.42, color: '#b0705a' }), shape({ at: [398, 160], s: 0.46, woman: true, color: '#a3645a' }), shape({ at: [505, 168], s: 0.44, color: '#b0705a' }), shape({ at: [588, 178], s: 0.42, woman: true, color: '#a3645a' }),
  P.lattice(228, 62, 84, 268, { lit: '#ffeec2', cols: 3, rows: 8 }), P.lattice(610, 62, 84, 268, { lit: '#ffeec2', cols: 3, rows: 8 }), P.pillar(222, 40, 336, 28), P.pillar(700, 40, 336, 28), P.lintel(0, 52), P.lantern(170, 52, 0.95), P.lantern(748, 52, 0.95, 0.8),
  // 신발장 위의 이름표와 쪽지
  rect(0, 318, 800, 140, fade([[0, '#b57b52'], [1, '#7c4c3a']])), rect(-10, 304, 820, 24, '#d49c6c', 6), rect(-10, 324, 820, 7, '#8c5a41'),
  line('M200,342 V450 M400,342 V450 M600,342 V450', '#8c5a41', 5),
  P.vase(104, 306, 1.15), place(330, 296, 1.25, -5, rect(-64, -44, 128, 76, '#3a1d3c', 8, { opacity: 0.16, transform: 'translate(4 6)' }), rect(-64, -44, 128, 76, '#fffaf0', 8), rect(-64, -44, 128, 24, '#e2725b', 8), circle(0, -36, 4, '#fff1c4'), line('M-40,2 h80', '#c9b6ae', 6), line('M-26,17 h52', '#e3d6cd', 4)),
  sway(1.2, 2.4, 520, 300, 0, path('M448,262 L560,250 L590,300 L470,312Z', '#fffaf0'), path('M448,262 L560,250 L566,226 L458,240Z', '#f3e4d2'), line('M486,284 l70,-8', '#eadccd', 4)), P.pen(632, 300, 1.25, 62), P.petals(8, { x: 80, y: -10 }), P.vignette(),
];

const s1 = () => [ // 현관
  P.sky('spring'), P.tree(60, 330, 1.25), P.tree(742, 330, 1.2, '#f7b3c6', 9), rect(0, 318, 800, 140, fade([[0, '#d9cbb8'], [1, '#b9a78f']])),
  rect(170, 60, 460, 268, '#f0d9b8'), rect(290, 92, 220, 236, '#ffe3a6'), rect(290, 92, 220, 236, fade([[0, '#ffcf7a', 0.2], [1, '#c98f62', 0.5]])), P.pendant(400, 132, 0.62, '#e2725b', 0.9), P.lattice(330, 170, 50, 90, { cols: 2, rows: 4 }), P.lattice(420, 170, 50, 90, { cols: 2, rows: 4 }), rect(290, 300, 220, 28, '#c98f62'),
  P.lattice(178, 92, 96, 236, { cols: 3, rows: 7 }), P.lattice(526, 92, 96, 236, { cols: 3, rows: 7 }), P.pillar(282, 60, 330, 24), P.pillar(518, 60, 330, 24), P.pillar(170, 60, 330, 26), P.pillar(630, 60, 330, 26), P.eaves(56), P.lantern(226, 74, 0.8), P.lantern(574, 74, 0.8, 0.9),
  rect(250, 326, 300, 16, '#cfc0ab', 3), rect(226, 340, 348, 18, '#beae98', 3),
  P.suitcase(196, 434, 1.02, '#e2725b'), person({ ...JI, at: [280, 178], s: 0.86, turn: 0.55, tilt: -2, eyes: 'open', brows: 'worry', mouth: 'small', look: [3.4, 0], legs: { color: '#6d88b5' }, left: { to: [-76, 172], hand: 'fist' } }),
  person({ ...MIN, at: [520, 168], s: 0.88, turn: -0.55, tilt: 2, brows: 'worry', mouth: 'wavy', look: [-3.4, 1], sweat: true, beat: 1.2, legs: { color: '#5a5670' }, right: { to: [58, 26], hand: 'open', elbow: [98, 96] } }), P.suitcase(626, 438, 1.02, '#5f8fbf'), P.petals(12),
];

const s2 = () => [ // 저녁 식탁
  wallHanok(), P.lattice(70, 78, 130, 170, { cols: 4, rows: 5, lit: '#ffd98f' }), P.lattice(600, 78, 130, 170, { cols: 4, rows: 5, lit: '#ffd98f' }), P.frame(400, 128, 150, 86, [P.branch(-70, 10, 0.5, -8)], '#8c5a41'), P.pendant(240, 92, 0.8), P.pendant(560, 92, 0.8),
  person({ ...JI, at: [180, 196], s: 0.68, turn: 0.4, mouth: 'talk', eyes: 'happy', right: { to: [40, 170], hand: 'fist', hold: line('M-4,8 l26,-34 M4,10 l24,-32', '#b57b52', 3.4) } }), person({ ...HO, at: [292, 190], s: 0.7, turn: -0.4, eyes: 'happy', mouth: 'grin', beat: 0.7 }), person({ ...SO, at: [566, 196], s: 0.68, turn: -0.2, mouth: 'small', beat: 1.5 }),
  [410, 468, 660].map((x, i) => P.cushion(x + 8, 314, 0.8, ['#e58a9b', '#7f9cc4', '#8fae9f'][i])), P.cushion(82, 316, 0.8, '#f0c26c'),
  P.table(400, 324, 720, '#b57b52', 150), P.pot(400, 326, 1, '#6d5560'), P.banchan(180, 336, 0.9), P.banchan(500, 336, 0.9), P.bowl(130, 364, 0.95, '#fbf4ea', '#fffdf6', true), P.bowl(292, 368, 0.95, '#fbf4ea', '#fffdf6', true), P.bowl(566, 368, 0.95, '#fbf4ea', '#fffdf6', true), [420, 486, 684].map(x => P.plate(x, 366, 0.7)), P.glass(236, 372, 0.9), P.glass(628, 376, 0.9, '#cfe6ee'), P.vignette(),
];

const s3 = () => [ // 자기소개
  wallHanok(), P.pane(300, 84, 200, 130, { sky: 'dusk', view: P.tree(150, 150, 0.7), frame: '#a86a47', cols: 3 }), P.lattice(80, 80, 120, 180, { lit: '#ffe3a6' }), P.lattice(600, 80, 120, 180, { lit: '#ffe3a6' }), P.lantern(250, 40, 0.8), P.lantern(550, 40, 0.8, 1),
  P.beam(330, 40, 140, 380, 0, '#fff0c0', 0.5), P.rug(400, 396, 640, 120, '#e9c3b0'),
  person({ ...MIN, at: [92, 206], s: 0.76, turn: 0.85, look: [4, 0], mouth: 'small' }), person({ ...YU, at: [206, 184], s: 0.72, turn: 0.75, look: [4, 0], mouth: 'smile', beat: 0.9 }), person({ ...TAE, at: [602, 184], s: 0.72, turn: -0.75, look: [-4, 0], mouth: 'talk', beat: 1.6 }), person({ ...SO, at: [712, 206], s: 0.76, turn: -0.85, look: [-4, 0], mouth: 'smile', beat: 2.2 }),
  person({ ...JI, at: [400, 160], s: 0.98, mouth: 'talk', eyes: 'open', brows: 'up', blush: 0.7, chest: badge(), left: { to: [-34, 168], hand: 'open' }, right: { to: [92, 96], hand: 'open', bend: -1 } }),
  P.bubble(452, 66, 104, 44, { tail: -1, lines: 2 }), [92, 710].map(x => P.cushion(x, 420, 1.1, '#e58a9b')), P.cushion(400, 432, 1.3, '#f0c26c'), P.vignette(),
];

const s4 = () => [ // 늦게 도착한 사람
  wallHanok('#ffe9bd', '#e8d3bd'), rect(270, 40, 260, 290, '#3c4568'), P.sky('rainNight', 282, 44, 236, 262), P.rain(282, 44, 236, 262, 30), rect(282, 300, 236, 30, '#7b8199'), P.lattice(180, 44, 96, 286, { cols: 3, rows: 8, lit: '#ffe3a6' }), P.lattice(524, 44, 96, 286, { cols: 3, rows: 8, lit: '#ffe3a6' }), P.pillar(280, 40, 332, 24), P.pillar(520, 40, 332, 24), P.lantern(110, 40, 0.9), P.lantern(690, 40, 0.9, 0.7),
  person({ ...TAE, at: [400, 142], s: 0.94, wear: 'coat', color: '#b98a5e', tilt: -4, brows: 'worry', mouth: 'smile', blush: 0.7, legs: { color: '#4b4a63' }, right: { to: [84, 176], hand: 'fist', hold: P.closedUmbrella(4, -10, 1.35, 8) }, left: { to: [-40, -44], hand: 'open', behind: false, elbow: [-98, 30] }, above: [[-30, -72], [6, -80], [36, -66], [-52, -40]].map(([x, y], i) => bob(0, 12, 0.9, i * 0.4, path(`M${x},${y} q-6,10 0,12 q6,-2 0,-12Z`, '#a9def5'))) }),
  [[340, 424], [372, 434], [446, 430]].map(([x, y]) => oval(x, y, 15, 4, '#a9cfe6', { opacity: 0.75 })),
  person({ ...JI, view: 'back', at: [112, 232], s: 0.98, tilt: 5 }), person({ ...HO, view: 'back', hairStyle: 'comma', at: [690, 226], s: 1, tilt: -5, beat: 1, right: { to: [40, 40], elbow: [104, 60], hand: 'open' } }), P.vignette(),
];

const HAND = (x, y, r, skin, cloth, holding = '') => place(x, y, 1, r, line('M0,120 V46', dark(cloth, 0.04), 46), line('M0,54 V44', dark(cloth, 0.24), 47), rect(-13, 8, 26, 34, skin, 9), oval(0, 0, 21, 22, skin), [-14, -5, 5, 14].map((fx, i) => rect(fx - 4.6, [-34, -40, -39, -31][i], 9.4, 34, skin, 4.7)), el('rect', { x: -31, y: -13, width: 11, height: 30, rx: 5.5, fill: skin, transform: 'rotate(-38 -25 2)' }), line('M-9.4,-8 v-14 M0,-9 v-17 M9.4,-8 v-14', dark(skin, 0.14), 1.6), holding);
const s5 = () => [ // 장보기 회의: 위에서 본 식탁
  rect(0, 0, 800, 450, '#c98f62'), line('M0,62 H800 M0,150 H800 M0,238 H800 M0,326 H800 M0,414 H800', '#b57b52', 3), P.halo(400, 190, 420, '#fff0c4', 0.5),
  P.paper(400, 214, 250, 268, -3, { lines: 0, art: [rect(-106, -112, 212, 26, '#f7d9b7', 5), line('M-60,-99 h120', '#c98f62', 6), [0, 1, 2, 3].map(i => g(rect(-104 + (i % 2) * 108, -72 + Math.floor(i / 2) * 92, 100, 82, '#fff', 8, { stroke: '#e9d3bf', 'stroke-width': 3 }), i === 0 ? [line('M-88,-22 h60 M-88,-8 h40', '#c9b6ae', 4), P.heart(-20, -56, 0.7)] : pop(5, -54 + (i % 2) * 108, -30 + Math.floor(i / 2) * 92, i * 1.1, line(`M${-88 + (i % 2) * 108},${-28 + Math.floor(i / 2) * 92} h${64 - i * 8}`, '#e2a07e', 5))))] }),
  P.mug(196, 196, 1.5, '#7f9cc4'), place(604, 168, 1, 0, circle(0, 0, 44, '#fbf4ea'), circle(0, 0, 33, '#f1e4d2'), [[-12, -8], [10, -12], [0, 12], [18, 8]].map(([x, y], i) => circle(x, y, 9, ['#e24b5e', '#f0a24a', '#8fbf6a', '#f0c26c'][i]))),
  HAND(130, 330, 52, '#ffe4d4', '#f0a7a0'), sway(4, 1.6, 640, 420, 0, HAND(618, 320, -44, '#fcd6bd', '#8fb0d8', [])), sway(3, 1.9, 300, 60, 0.6, HAND(236, 70, 142, '#fcd6bd', '#e9b45f')), HAND(560, 52, 204, '#ffe4d4', '#8bbf9f'),
  sway(5, 1.1, 372, 420, 0, HAND(384, 384, -6, '#ffe4d4', '#b7a4d6'), place(376, 352, 1.3, 26, rect(-4, -74, 8, 66, '#7d4767', 3), path('M-4,-8 L0,6 L4,-8Z', '#f0cf84'))), P.vignette(),
];

const s6 = () => [ // 마당 단체 사진
  P.sky('spring'), P.cloud(180, 76, 0.8), P.cloud(620, 60, 0.7), P.hills(214, ['#c9d8ea', '#b5cbb4']), P.hanok(400, 252, 1.15), P.tree(70, 316, 1.6), P.tree(738, 316, 1.6, '#f7b3c6', 12), rect(0, 250, 800, 210, fade([[0, '#e6d8b8'], [1, '#cdb98f']])), oval(400, 300, 360, 26, '#f9d0da', { opacity: 0.6 }),
  person({ ...TAE, at: [250, 196], s: 0.6, mouth: 'smile', turn: 0.3, right: { to: [86, 20], hand: 'open', bend: -1 }, legs: { color: '#4b4a63' } }), person({ ...SO, at: [345, 206], s: 0.58, eyes: 'happy', mouth: 'grin', beat: 0.6, legs: { color: '#7d6a8a' } }), person({ ...HO, at: [440, 198], s: 0.6, eyes: ['happy', 'open'], mouth: 'cat', beat: 1.2, right: { to: [60, 6], hand: 'open', elbow: [98, 74] }, legs: { color: '#5a5670' } }), person({ ...YU, at: [536, 208], s: 0.58, mouth: 'talk', turn: -0.4, brows: 'up', beat: 1.7, left: { to: [-88, 30], hand: 'open', bend: -1, wave: 10 }, legs: { color: '#6d88b5' } }),
  person({ ...JI, at: [630, 214], s: 0.58, turn: -0.7, mouth: 'smile', lean: -7, beat: 0.3, legs: { color: '#c86f88', left: [-60, 430], right: [46, 440] } }),
  // 삼각대
  g(line('M118,250 L74,436 M118,250 L118,440 M118,250 L166,436', '#4a3f52', 7), rect(88, 196, 64, 48, '#4a3f52', 8), rect(104, 186, 22, 12, '#4a3f52', 3), circle(128, 220, 17, '#2d2638'), circle(128, 220, 11, '#7f9cc4'), circle(124, 216, 3.4, '#fff'), glim(0.1, 1, 0.5, 0, P.halo(98, 206, 16, '#ff5f5f', 0.9), circle(98, 206, 4, '#ff6a5e'))), P.petals(16),
];

const s7 = () => [ // 주방, 둘만
  P.room({ wall: '#dfe3dc', floor: '#b98a63', horizon: 420, night: 0.12 }), P.pane(300, 66, 200, 136, { sky: 'night', view: [P.moon(440, 112, 18), P.stars(14, 300, 66, 190, 90), P.branch(296, 96, 0.5, 6)], frame: '#fff8ec', cols: 2 }), P.shelf(72, 150, 170, [P.books(92, 150), P.mug(180, 150, 0.9, '#f0c26c', false), P.plant(218, 152, 0.4)]), P.shelf(560, 150, 170, [P.dishes(600, 148, 3, 0.8), P.glass(660, 150, 0.9), P.glass(690, 150, 0.9, '#cfe6ee')]), P.pendant(400, 58, 0.7, '#e2725b', 0.9),
  P.counter(-10, 262, 820, { body: '#8fae9f', h: 200 }), rect(286, 252, 228, 16, '#c9d4da', 6), P.tap(384, 258, 1.05), P.bubbles(400, 254, 14, 170), P.dishes(620, 262, 6), P.dishes(212, 262, 3, 0.9),
  person({ ...JI, view: 'back', at: [300, 176], s: 0.98, tilt: 5, wear: 'apron', color2: '#fbeed8', left: { to: [-10, 118], elbow: [-74, 156] }, right: { to: [70, 112], elbow: [82, 164] } }), person({ ...MIN, view: 'back', at: [502, 166], s: 1, tilt: -5, beat: 1.1, wear: 'apron', color2: '#f4d3b5', left: { to: [-70, 116], elbow: [-86, 166] }, right: { to: [20, 118], elbow: [78, 160] } }), P.bubbles(400, 214, 8, 220, 4), P.vignette('#1d1b45', 0.4),
];

const s8 = () => [ // 복도 인사
  rect(0, 0, 800, 450, '#6b4a4f'), path('M0,0 H800 L560,96 H240Z', '#54383f'), path('M0,450 H800 L560,300 H240Z', '#a06a4c'), line('M400,300 V450 M320,300 L180,450 M480,300 L620,450', '#83523f', 3), rect(240, 96, 320, 204, '#7f5956'), P.lattice(330, 116, 140, 184, { lit: '#6f7fae', cols: 4, rows: 6 }), P.moon(400, 176, 16),
  path('M0,30 L240,104 V300 L0,440Z', '#8d6256'), path('M800,30 L560,104 V300 L800,440Z', '#8d6256'),
  path('M26,92 L122,112 V376 L26,430Z', '#ffd98f'), path('M160,120 L214,130 V322 L160,352Z', '#4c3a4b'), path('M774,92 L678,112 V376 L774,430Z', '#ffd98f'), path('M640,120 L586,130 V322 L640,352Z', '#4c3a4b'),
  P.halo(80, 260, 200, '#ffc66b', 0.5), P.halo(720, 260, 200, '#ffc66b', 0.5), P.lantern(292, 62, 0.72), P.lantern(508, 62, 0.72, 1, 0.75), glim(0.25, 1, 1.3, 0, P.lantern(400, 84, 0.5, 0.4)),
  person({ ...YU, at: [330, 214], s: 0.5, wear: 'pajama', color: '#cfe0f2', color2: '#f39db0', sleeve: undefined, turn: 0.4, eyes: 'happy', mouth: 'smile', legs: { color: '#cfe0f2' }, beat: 0.8 }), person({ ...HO, at: [474, 210], s: 0.52, wear: 'pajama', color: '#f3ddb0', color2: '#8fae9f', turn: -0.4, eyes: 'sleepy', mouth: 'oh', legs: { color: '#f3ddb0' }, beat: 1.4 }),
  person({ ...JI, at: [140, 178], s: 0.96, wear: 'pajama', color: '#f7cfd0', color2: '#e2725b', turn: 0.7, mouth: 'smile', eyes: 'soft', right: { to: [96, 30], hand: 'open', bend: -1, wave: 12 }, legs: { color: '#f7cfd0' } }), person({ ...MIN, at: [664, 170], s: 0.98, wear: 'pajama', color: '#aebfe2', color2: '#fff1c4', turn: -0.7, mouth: 'smile', beat: 1.1, left: { to: [-46, 176], hand: 'fist', hold: place(0, 0, 1, 0, line('M0,8 C-30,40 20,46 -8,70', '#fbf4ea', 5), rect(-10, -4, 20, 18, '#fbf4ea', 4)) }, legs: { color: '#aebfe2' } }), P.vignette('#2a1730', 0.5),
];

// 결과 쪽지
const r1 = () => [ // 햇살: 옆자리 예약석
  wallHanok('#ffe9bd', '#fbe9cc'), P.pane(478, 72, 236, 158, { sky: 'spring', view: P.tree(650, 260, 0.9), frame: '#a86a47', cols: 3 }), P.beam(470, 60, 240, 390, -260, '#fff0b4', 0.7), P.lattice(70, 78, 120, 176), P.table(250, 330, 380, '#b57b52', 130), P.bowl(130, 334, 1, '#fbf4ea', '#fffdf6', true), P.banchan(206, 334, 0.9),
  person({ ...JI, at: [410, 152], s: 1.06, turn: 0.35, eyes: 'happy', mouth: 'grin', blush: 0.7, right: { to: [112, 214], hand: 'open', wave: 5 }, left: { to: [-42, 226] } }), P.cushion(600, 410, 1.7, '#f0c26c'), [[556, 366], [606, 354], [652, 370]].map(([x, y], i) => glim(0.1, 1, 0.8, i * 0.3, P.spark(x, y, 0.9, '#fff7d0'))), P.petals(8),
];
const r2 = () => [ // 관찰: 조용한 기억 수집가
  P.room({ wall: '#dfe3ea', floor: '#b98a63', horizon: 330 }), P.pane(70, 60, 300, 220, { sky: 'dusk', view: [P.hills(240, ['#c08aa0', '#8f7aa0']), P.branch(66, 84, 0.8, 8)], frame: '#a86a47', cols: 3, curtain: '#f3dcd2' }), P.halo(220, 170, 260, '#ffd3a0', 0.5), shape({ at: [560, 196], s: 0.5, color: '#b9a7b5' }), shape({ at: [630, 186], s: 0.54, woman: true, color: '#ab98ab' }), shape({ at: [704, 200], s: 0.5, color: '#b9a7b5' }), rect(500, 306, 270, 16, '#a88f8f', 6),
  person({ ...SO, at: [330, 156], s: 1.1, turn: 0.7, eyes: 'soft', look: [4, 0], mouth: 'small', left: { to: [-8, 196], hand: 'rest' }, right: { to: [44, 186], elbow: [72, 214], hand: 'fist', hold: P.pen(-4, 16, 1.1, 28) }, above: '' }), place(334, 398, 1.2, -4, path('M-62,-30 L0,-22 L62,-30 V26 L0,34 L-62,26Z', '#fffaf0'), line('M0,-22 V34', '#d8c4b4', 3), line('M-50,-14 l38,5 M-50,-2 l38,5 M-50,10 l26,4 M12,-9 l38,-5 M12,3 l30,-4', '#b9a5b5', 3)), P.glim(0.2, 1, 1.2, 0, P.spark(420, 330, 0.9)), P.vignette('#3a2750', 0.3),
];
const r3 = () => [ // 유머: 긴장 해제 담당
  wallHanok(), P.lattice(80, 80, 120, 180), P.lattice(600, 80, 120, 180), P.lantern(260, 40, 0.8), P.lantern(540, 40, 0.8, 1), P.rug(400, 400, 620, 110, '#e9c3b0'),
  person({ ...JI, at: [120, 236], s: 0.8, turn: 0.6, eyes: 'tight', mouth: 'grin', lean: 7, tilt: 7, tear: true, left: { to: [-8, 190] }, right: { to: [8, 196] } }), person({ ...TAE, at: [690, 230], s: 0.82, turn: -0.6, eyes: 'happy', mouth: 'grin', lean: -8, tilt: -8, beat: 0.8, left: { to: [-6, 192] }, right: { to: [10, 196] } }), person({ ...SO, at: [240, 262], s: 0.72, turn: 0.4, eyes: 'happy', mouth: 'grin', beat: 1.4 }),
  sway(3, 0.6, 410, 430, 0, person({ ...HO, at: [410, 142], s: 0.92, eyes: ['open', 'happy'], mouth: 'cat', brows: 'up', tilt: 8, left: { to: [-104, 4], hand: 'point', elbow: [-108, 78] }, right: { to: [30, -84], hand: 'open', elbow: [104, -8] }, legs: { color: '#5a5670', left: [-74, 400], right: [10, 446] } })), [[300, 120], [520, 110], [560, 210]].map(([x, y], i) => pop(2.4, x, y, i * 0.7, P.spark(x, y, 1.3, '#f0b64a'))),
];
const r4 = () => [ // 직진: 첫날의 초대장
  P.sky('spring'), P.hills(280, ['#d5dfee', '#bfd3bc']), P.tree(120, 390, 2.3), P.tree(690, 390, 2.2, '#f7b3c6', 11), rect(0, 372, 800, 90, fade([[0, '#dfe3b8'], [1, '#c3cf97']])), P.halo(400, 200, 280, '#fff6d8', 0.7),
  person({ ...MIN, at: [400, 146], s: 1.12, eyes: 'open', brows: 'up', mouth: 'smile', blush: 0.8, look: [0, 0], left: { to: [-26, 190], hand: 'fist' }, right: { to: [28, 190], hand: 'fist' }, above: bob(0, -5, 1.2, 0, P.envelope(0, 178, 1.7, -3), P.heart(0, 184, 0.9, '#ffffff')) }), P.petals(18),
];

export default {
  'first-impression-00': cover, 'first-impression-01': s1, 'first-impression-02': s2, 'first-impression-03': s3, 'first-impression-04': s4, 'first-impression-05': s5, 'first-impression-06': s6, 'first-impression-07': s7, 'first-impression-08': s8,
  'first-impression-r1': r1, 'first-impression-r2': r2, 'first-impression-r3': r3, 'first-impression-r4': r4,
};
