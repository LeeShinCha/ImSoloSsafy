// 1-7 집사 테스트: 고양이가 본 집사의 하루
import { bob, circle, fade, g, glim, halo, line, move, oval, path, place, pop, rect, sway } from './kit.js';
import { cat, bird, pawPrint } from './cat.js';
import { person } from './people.js';
import * as P from './props.js';

const BUTLER = { hairStyle: 'part', hairColor: '#4a3340', wear: 'knit', color: '#8fb7ae' };
const HOME = { wall: '#f7e6d3', floor: '#d3a077' };
const spring = (x, y, w, h, extra = '') => P.pane(x, y, w, h, { sky: 'spring', view: [P.tree(x + w * 0.76, y + h + 60, 1), extra], cols: 2, curtain: '#fbe3dc' });
const board = (x, y, r = 0, s = 1) => place(x, y, s, r, rect(-58, -78, 116, 156, '#a86a47', 8), rect(-50, -66, 100, 136, '#fffaf0', 3), rect(-20, -86, 40, 16, '#c9b46a', 5), line('M-36,-48 h72', '#c98f62', 7), [0, 1, 2, 3].map(i => [rect(-38, -30 + i * 23, 13, 13, 'none', 3, { stroke: '#c9b6ae', 'stroke-width': 2.6 }), line(`M-16,${-23 + i * 23} h${50 - (i % 2) * 14}`, '#dccbbf', 4.4)]));
const toy = (x1, y1, x2, y2, beat = 0) => g(line(`M${x1},${y1} L${x2},${y2}`, '#b57b52', 5), sway(16, 0.9, x2, y2, beat, line(`M${x2},${y2} q10,30 0,58`, '#8a6d74', 2.4), place(x2, y2 + 62, 1, 0, path('M0,-6 C16,2 14,22 0,34 C-14,22 -16,2 0,-6Z', '#e58a9b'), path('M0,-6 C24,4 26,16 18,26 C10,18 2,8 0,-6Z', '#f0c26c'), path('M0,-6 C-24,4 -26,16 -18,26 C-10,18 -2,8 0,-6Z', '#7f9cc4'))));

const cover = () => [
  P.room({ ...HOME, horizon: 300 }), spring(70, 58, 190, 150), P.shelf(560, 150, 190, [P.books(580, 150), P.plant(668, 152, 0.5), P.mug(716, 150, 0.9, '#7f9cc4', false)]), P.halo(400, 220, 300, '#fff0c4', 0.5),
  cat({ at: [400, 176], s: 1.24, eyes: 'open', glasses: true, mouth: 'smile', look: [0, 4], tail: true, paws: [line('M-16,100 L-40,150', '#f4b069', 28)] }),
  P.lowTable(400, 356, 560, 92, '#a86a47'), P.paper(384, 344, 190, 104, -4, { lines: 0, art: [line('M-66,-34 h84', '#c98f62', 7), [0, 1, 2].map(i => [rect(-68, -16 + i * 19, 11, 11, 'none', 2, { stroke: '#c9b6ae', 'stroke-width': 2.4 }), line(`M-48,${-10 + i * 19} h${64 - i * 12}`, '#dccbbf', 4)]), pawPrint(58, 22, 1.2)] }),
  place(556, 344, 1, 0, rect(-36, -14, 72, 26, '#6d4738', 6), rect(-29, -18, 58, 20, '#d8475a', 5), oval(0, -11, 20, 5, '#ee7788')), [0, 1, 2, 3].map(i => P.paper(204 + (i % 2) * 5, 350 - i * 6, 104, 44, (i % 2) * 4 - 2, { lines: i === 3 ? 3 : 0, corner: false })), P.pen(280, 372, 1.1, 70),
  bob(0, 30, 0.62, 0, line('M430,298 L470,300', '#f4b069', 32), oval(480, 304, 24, 17, '#fff2de'), line('M474,306 v9 M486,306 v9', '#d9b9a4', 2.4)), P.vignette(),
];
const s1 = () => [ // 아침 침대
  P.room({ ...HOME, wall: '#fbeedd', horizon: 320 }), spring(500, 54, 210, 158), P.beam(500, 54, 210, 380, -230, '#fff0b4', 0.75), P.frame(170, 120, 110, 84, [P.branch(-52, 6, 0.4, -6)], '#c98f62'),
  rect(40, 176, 26, 260, '#b57b52', 10), rect(50, 318, 720, 60, '#fdf4ea', 16), place(178, 300, 2.5, -6, P.pillow(0, 0, 1.15, '#ffffff')),
  place(214, 276, 1.02, -72, person({ ...BUTLER, at: [0, 0], s: 1, eyes: ['sleepy', 'closed'], mouth: 'wavy', wear: 'pajama', color: '#cfe0f2', color2: '#7f9cc4', left: { to: [-40, 180] }, right: { to: [40, 180] } })),
  path('M296,276 C380,232 560,236 780,262 V460 H270 C262,390 270,310 296,276Z', '#a9bfe0'), line('M300,292 C390,250 560,252 780,280', '#dfe9f7', 13), line('M430,330 C450,370 440,400 430,440 M600,320 C610,360 604,400 590,440', '#91a9cf', 4), [[360, 350], [500, 390], [680, 350], [560, 320], [720, 410]].map(([x, y]) => P.heart(x, y, 0.7, '#c9d8f0')),
  cat({ at: [414, 152], s: 1.02, mouth: 'flat', eyes: 'open', look: [-5, 5], paws: [line('M14,104 V152', '#f4b069', 26), oval(16, 160, 17, 11, '#fff2de')] }), sway(9, 0.55, 396, 250, 0, line('M396,252 L322,262', '#f4b069', 27), oval(312, 263, 19, 15, '#fff2de')), P.petals(5, { color: '#fff2c4' }), P.vignette('#7a4a2c', 0.25),
];
const HANDS = (x, y, r, side) => place(x, y, 1.05, r, line('M0,130 V50', '#7aa89d', 50), line('M0,60 V48', '#5f8b83', 51), rect(-14, 8, 28, 38, '#fcd6bd', 9), oval(0, 0, 23, 24, '#fcd6bd'), [-15, -5, 6, 16].map((fx, i) => place(fx, -8, 1, (i - 1.5) * 9, rect(-5, [-26, -33, -32, -24][i], 10, 34, '#fcd6bd', 5))), place(-23 * side, 4, 1, -50 * side, rect(-6, -26, 12, 32, '#fcd6bd', 6)));
const s2 = () => [ // 노트북 앞
  P.room({ wall: '#e6ecea', floor: '#c99a70', horizon: 300 }), P.shelf(70, 128, 180, [P.books(88, 128), P.plant(200, 130, 0.5, '#e58a9b')]), P.pane(560, 50, 180, 130, { sky: 'day', view: P.cloud(650, 100, 0.8) }), rect(-10, 268, 820, 200, fade([[0, '#d9ab7f'], [1, '#b9835a']])), rect(-10, 262, 820, 12, '#e8c39c'), P.plant(98, 278, 0.95, '#7f9cc4'), P.mug(690, 292, 1.5, '#e58a9b'),
  rect(236, 62, 328, 208, '#5d5872', 12), rect(248, 74, 304, 184, '#f6fbff', 4), rect(262, 88, 130, 9, '#7f9cc4', 4), [0, 1, 2, 3, 4].map(i => rect(262, 110 + i * 18, [230, 190, 250, 160, 210][i], 6, '#cfd8e6', 3)), rect(420, 206, 60, 40, '#f3c1a6', 4), rect(488, 190, 42, 56, '#8fae9f', 4),
  path('M206,274 H594 L650,392 H150Z', '#a9a4bd'), path('M226,284 H574 L604,342 H196Z', '#6b667f'), [0, 1, 2].map(r => [...Array(13)].map((_, i) => rect(214 - r * 9 + i * (28 + r * 1.4), 290 + r * 17, 23, 12, '#8d88a6', 3))), rect(330, 352, 140, 30, '#c3bfd3', 5), path('M150,392 H650 V402 H150Z', '#8c87a3'),
  cat({ at: [300, 244], s: 1.12, pose: 'lie', eyes: 'half', mouth: 'smile', tilt: -8 }), [[560, 196], [598, 170]].map(([x, y], i) => pop(2.2, x, y, i * 0.5, P.bubble(x - 20, y - 18, 40, 26, { lines: 1, tail: 0 }))), sway(3, 1.1, 96, 470, 0, HANDS(104, 354, 20, 1)), sway(3, 1.1, 704, 470, 0.6, HANDS(700, 354, -20, -1)), P.vignette(),
];
const s3 = () => [ // 상자
  P.room({ ...HOME, horizon: 296 }), P.sofa(640, 312, 280, '#8fae9f'), P.pillow(560, 238, 0.9, '#f3c1a6', -8), P.pane(80, 56, 180, 140, { sky: 'day', view: P.cloud(160, 110, 0.8), curtain: '#fbe3dc' }), P.lamp(330, 300, 1.1), P.rug(400, 392, 660, 100, '#f0c9bd'),
  oval(392, 420, 230, 18, '#3a1d3c', { opacity: 0.18 }), path('M196,210 L268,176 H516 L588,210Z', '#a9774c'), rect(206, 200, 372, 60, '#8a5a3a'),
  bob(0, 13, 1.7, 0, cat({ at: [392, 206], s: 1.5, pose: 'peek', eyes: 'wide', look: [0, -4] })),
  path('M190,228 L134,268 L150,284 L206,246Z', '#dfb284'), path('M594,228 L650,268 L634,284 L578,246Z', '#c99768'), rect(190, 228, 404, 190, fade([[0, '#d6a574'], [1, '#bb8656']]), 4), rect(190, 228, 404, 9, '#e5bd90'), path('M190,234 L172,300 L300,306 L320,234Z', '#e0b58a'), path('M594,234 L612,300 L480,306 L460,234Z', '#d4a270'), rect(362, 306, 60, 112, '#f0d9ae', 0, { opacity: 0.7 }), line('M214,384 h56 M214,398 h36', '#9a6a42', 5), place(544, 382, 1, 0, line('M-14,14 V-16 M-14,-16 l-7,9 M-14,-16 l7,9 M10,14 V-16 M10,-16 l-7,9 M10,-16 l7,9', '#9a6a42', 4)),
  oval(340, 233, 21, 14, '#fff2de'), oval(444, 233, 21, 14, '#fff2de'), line('M334,235 v9 M346,235 v9 M438,235 v9 M450,235 v9', '#d9b9a4', 2.4), line('M660,410 q24,-12 40,4 t40,-2', '#f0d9ae', 9), P.vignette(),
];
const s4 = () => [ // 소파 밑
  P.room({ wall: '#efe0cf', floor: '#c98f62', horizon: 236 }), rect(560, 0, 200, 240, '#fff1cf'), P.halo(660, 130, 190, '#fff0c4', 0.6), rect(548, 0, 16, 246, '#a86a47'), rect(756, 0, 16, 246, '#a86a47'),
  // 손님의 발
  move(0, 0, line('M628,-10 L624,214', '#6d7fa8', 40), line('M690,-10 L694,214', '#6d7fa8', 40), bob(0, -6, 0.7, 0, path('M598,234 C598,208 612,204 646,206 V238 H602Z', '#e2725b'), rect(598, 232, 50, 8, '#fffaf0', 3)), path('M672,234 V206 C706,204 722,208 722,234 L718,238 H672Z', '#e2725b'), rect(670, 232, 52, 8, '#fffaf0', 3)), oval(660, 246, 96, 9, '#3a1d3c', { opacity: 0.15 }),
  P.rug(640, 300, 260, 46, '#e9b8bd'),
  // 소파
  rect(-30, -20, 520, 250, '#8fae9f', 30), rect(-30, 150, 540, 116, '#a5c1b2', 26), line('M236,0 V262', '#7a9a8b', 4), rect(-30, 236, 548, 30, '#7a9a8b', 12), path('M-20,262 H510 L500,392 H-20Z', '#2b1a2e'), path('M-20,262 H510 L506,300 H-20Z', '#1d1022', { opacity: 0.7 }), rect(462, 262, 30, 134, '#6d4738', 6), rect(20, 262, 30, 134, '#6d4738', 6),
  // 어둠 속의 눈
  bob(6, 0, 2.6, 0, g({ opacity: 0.42 }, cat({ at: [262, 334], s: 1.02, pose: 'peek', ears: 0.35, eyes: 'wide', mouth: 'none' })), halo(236, 338, 34, '#ffe08a', 0.55), halo(290, 338, 34, '#ffe08a', 0.55), glim(0.75, 1, 1.4, 0, oval(236, 338, 14, 15, '#ffdf76'), oval(290, 338, 14, 15, '#ffdf76'), oval(238, 339, 8, 12, '#2f1b2c'), oval(292, 339, 8, 12, '#2f1b2c'), circle(233, 333, 4, '#fff'), circle(287, 333, 4, '#fff'))),
  sway(5, 1.4, 340, 376, 0, line('M330,378 C380,388 416,376 432,356', '#8d6250', 18), line('M426,362 L432,356', '#7a4a3c', 17)), P.vignette('#1d1022', 0.35),
];
const s5 = () => [ // 창가의 새
  P.room({ wall: '#f3e3d3', floor: '#c98f62', horizon: 420 }), P.pane(90, 34, 620, 270, { sky: 'spring', view: [P.hills(250, ['#c9dbe8', '#bcd3bb']), P.branch(330, 116, 1.6, 4), P.petals(8)], cols: 3, curtain: '#fbe3dc', frame: '#fff8ec' }), bird(568, 118, 1.35),
  rect(60, 312, 680, 22, '#fff8ec', 6), rect(60, 330, 680, 8, '#d9c5b1', 3), P.plant(150, 314, 0.8), P.beam(300, 60, 260, 380, -140, '#fff6d8', 0.4), cat({ at: [350, 154], s: 0.96, pose: 'back', tilt: 9 }), P.vignette(),
];
const s6 = () => [ // 현관 마중
  P.room({ wall: '#f4dfc9', floor: '#c98f62', horizon: 316 }), rect(470, 30, 250, 290, '#6b4a4f'), P.sky('dusk', 486, 42, 218, 278), P.city(486, 300, 220, 120, '#8f6a86', '#ffe3a1'), P.door(742, 320, 60, 286, '#a86a47', -1), P.shelf(60, 156, 190, [P.vase(96, 156, 0.8), P.frame(160, 128, 40, 44, P.heart(0, 4, 0.8)), P.plant(216, 158, 0.46)]), P.lamp(330, 314, 1.05), rect(420, 340, 380, 120, '#a98a78'), rect(420, 334, 380, 10, '#8a6552'), P.halo(560, 200, 240, '#ffd98c', 0.45),
  person({ ...BUTLER, at: [590, 150], s: 0.92, wear: 'coat', color: '#8a7fa6', turn: -0.7, look: [-3, 4], eyes: 'happy', mouth: 'grin', legs: { color: '#5a5670' }, right: { to: [54, 188], hand: 'fist', hold: place(0, 0, 1, 0, line('M0,0 V22', '#a86a47', 5), rect(-34, 20, 68, 50, '#b57b52', 8), rect(-34, 34, 68, 6, '#8a5a3a')) }, left: { to: [-70, 164], hand: 'open' } }),
  bob(-22, -8, 0.42, 0, cat({ at: [250, 262], s: 1, pose: 'walk', flipped: true, eyes: 'happy', mouth: 'talk' })), [[80, 330], [60, 360], [92, 390]].map(([x, y], i) => glim(0, 0.9, 0.42, i * 0.2, line(`M${x},${y} h-${34 + i * 8}`, '#fff6e6', 5))), pop(2, 330, 170, 0, P.heart(338, 176, 1.4)), P.vignette(),
];
const s7 = () => [ // 새 침대
  P.room({ wall: '#e7dfe9', floor: '#b98a63', horizon: 300, night: 0.08 }), P.pane(80, 50, 170, 140, { sky: 'night', view: [P.moon(190, 104, 17), P.stars(12, 80, 50, 170, 100)], curtain: '#c9b4d3' }), P.lamp(706, 306, 1.2, '#f6d79a', 0.9), P.shelf(400, 132, 180, [P.books(420, 132), P.plant(546, 134, 0.5)]), P.rug(400, 386, 720, 116, '#d9b7cd'),
  // 새 침대
  oval(232, 392, 158, 22, '#3a1d3c', { opacity: 0.17 }), path('M84,330 C84,280 380,280 380,330 C380,392 350,398 232,398 C114,398 84,392 84,330Z', '#8fa9d8'), oval(232, 330, 126, 34, '#6f8ac0'), oval(232, 338, 112, 26, '#fbf2e6'), [130, 180, 232, 284, 334].map(x => P.heart(x, 380, 0.8, '#b9c9ea')), path('M154,296 L188,262 L276,262 L310,296', 'none', { stroke: '#8fa9d8', 'stroke-width': 0 }), sway(8, 1.6, 372, 320, 0, line('M372,320 q12,8 10,22', '#8a6d74', 2.4), rect(366, 340, 34, 24, '#f0c26c', 4), circle(372, 346, 2.4, '#8a6d74')), [[120, 262], [330, 252], [230, 236]].map(([x, y], i) => glim(0.1, 1, 1, i * 0.4, P.spark(x, y, 1))),
  // 낡은 방석
  P.cushion(556, 398, 2.5, '#c79a86'), rect(496, 386, 22, 16, '#e2b9a0', 2, { transform: 'rotate(-8 506 392)' }), line('M494,384 l26,18', '#a8715c', 2, { 'stroke-dasharray': '4 4' }), cat({ at: [556, 218], s: 1.02, eyes: 'half', mouth: 'flat', tilt: 5 }), P.vignette('#1d1b45', 0.36),
];
const s8 = () => [ // 무릎 위
  P.room({ wall: '#cfc3d6', floor: '#9a7560', horizon: 320, night: 0.2 }), P.pane(80, 50, 180, 140, { sky: 'night', view: [P.moon(210, 104, 18), P.stars(14, 80, 50, 180, 110)], curtain: '#a893bd' }), P.sofa(420, 430, 560, '#7f93b8'), P.halo(660, 150, 260, '#ffd27a', 0.6), P.lamp(700, 318, 1.5, '#ffdf9c', 1),
  person({ ...BUTLER, at: [430, 140], s: 1.02, eyes: 'soft', look: [-1, 5], tilt: -6, mouth: 'smile', wear: 'hoodie', color: '#e3b98f', left: { to: [-96, 196], elbow: [-92, 150], hand: 'rest' }, right: { to: [70, 200], hand: 'rest' } }), path('M296,346 C340,312 540,312 584,346 L604,460 H276Z', '#8fae9f'), line('M306,352 C350,324 530,324 574,352', '#b9d0c4', 8), line('M330,400 h30 M400,420 h34 M480,396 h30 M530,430 h26', '#a5c1b2', 6),
  cat({ at: [444, 296], s: 0.98, pose: 'curl' }), bob(0, 6, 1.6, 0, place(500, 262, 1.05, 8, oval(0, 0, 25, 15, '#fcd6bd'), line('M-8,6 v7 M2,7 v7 M12,6 v6', '#e3b59b', 2.2)), line('M526,250 L540,300', '#e3b98f', 0)), [[330, 232], [312, 204], [298, 172]].map(([x, y], i) => glim(0, 0.95, 1.5, i * 0.5, line(`M${x},${y} h${12 + i * 4} l-${12 + i * 4},${13 + i * 4} h${12 + i * 4}`, '#fff6e6', 4))), P.vignette('#1d1b45', 0.42),
];
const r1 = () => [ // 밀착형
  P.room({ wall: '#f4dccb', floor: '#b98a63', horizon: 330, night: 0.05 }), P.pane(560, 50, 170, 140, { sky: 'snowNight', view: P.snow(560, 50, 170, 140, 16), curtain: '#e7b7ab' }), P.lamp(120, 330, 1.4, '#ffdf9c', 1), P.sofa(400, 452, 620, '#c78a86'), P.halo(400, 220, 300, '#ffd9a0', 0.5),
  person({ ...BUTLER, at: [400, 150], s: 1.12, eyes: 'happy', mouth: 'smile', blush: 0.9, tilt: 8, left: { to: [-30, 190] }, right: { to: [30, 190] } }), path('M296,262 C330,226 372,244 400,262 C428,244 470,226 504,262 C548,330 560,400 566,460 H234 C240,400 252,330 296,262Z', '#e8a28f'), path('M296,262 C330,226 372,244 400,262 C388,320 384,400 384,460 H234 C240,400 252,330 296,262Z', '#f0b5a2'), line('M400,264 C388,320 384,400 384,456', '#cf8270', 4), [[290, 330], [270, 400], [340, 380], [470, 320], [520, 390], [450, 410]].map(([x, y]) => P.heart(x, y, 0.9, '#fbd9cc')),
  cat({ at: [330, 262], s: 1.06, pose: 'lie', eyes: 'closed', mouth: 'smile', tilt: -10, blush: 0.85 }), line('M330,336 C300,366 292,392 300,410', '#f4b069', 24), oval(301, 414, 17, 11, '#fff2de'), line('M480,338 C500,366 500,390 490,404', '#f4b069', 24), oval(489, 410, 17, 11, '#fff2de'), [[210, 180], [590, 230], [250, 120]].map(([x, y], i) => bob(0, -14, 1.8, i * 0.6, P.heart(x, y, 1.1 + i * 0.2))), P.vignette(),
];
const r2 = () => [ // 공간 존중형
  P.room({ wall: '#e3e8e2', floor: '#c99a70', horizon: 330 }), rect(80, 20, 200, 314, '#fff1cf'), P.halo(180, 190, 200, '#ffe3a1', 0.6), rect(66, 10, 14, 326, '#a86a47'), rect(280, 10, 14, 326, '#a86a47'), rect(66, 6, 228, 14, '#a86a47'), path('M280,20 L372,50 V368 L280,334Z', '#c98f6b'), path('M296,52 L356,70 V184 L296,176Z', '#d9a785'), path('M296,196 L356,206 V334 L296,316Z', '#d9a785'), circle(358, 196, 6, '#f0cf84'), P.beam(80, 330, 200, 120, 60, '#fff0c4', 0.7),
  P.pane(600, 52, 150, 120, { sky: 'day', view: P.cloud(670, 100, 0.7) }), P.sofa(590, 438, 330, '#7f9cc4'), P.lamp(436, 336, 1.1), person({ ...BUTLER, at: [592, 176], s: 0.92, eyes: 'soft', look: [0, 6], tilt: -4, mouth: 'smile', left: { to: [-46, 160], hand: 'fist' }, right: { to: [46, 160], hand: 'fist' } }), P.lap(592, 396, 0.95, '#5f6f9a'), place(592, 332, 1, 0, path('M-66,-44 L0,-34 L66,-44 V14 L0,24 L-66,14Z', '#e2725b'), path('M-60,-48 L0,-38 L60,-48 V8 L0,18 L-60,8Z', '#fffaf0'), line('M0,-38 V18', '#d8c4b4', 3)), oval(530, 326, 15, 12, '#fcd6bd'), oval(654, 326, 15, 12, '#fcd6bd'),
  bob(8, -3, 0.8, 0, cat({ at: [250, 256], s: 0.94, pose: 'walk', flipped: true, eyes: 'open', mouth: 'smile' })), P.vignette(),
];
const r3 = () => [ // 준비형
  P.room({ ...HOME, horizon: 340 }), rect(70, 40, 440, 320, '#c98f62', 10), rect(84, 54, 412, 292, '#8f5f45', 4), [148, 246].map(y => rect(84, y, 412, 12, '#d9a577')), P.halo(290, 190, 260, '#ffe3a1', 0.25),
  [130, 214, 298].map((x, i) => g(rect(x - 32, 84, 64, 64, '#eef5f5', 10, { opacity: 0.88 }), rect(x - 32, 104, 64, 44, ['#e2a07e', '#d8b26a', '#b57b52'][i], 8), rect(x - 26, 72, 52, 14, ['#e58a9b', '#8fae9f', '#7f9cc4'][i], 5), pawPrint(x, 126, 0.7, '#fffaf0'))), P.books(370, 148, ['#7f9cc4', '#e58a9b', '#f0c26c', '#8fae9f', '#b7a4d6'], 54), P.plant(462, 150, 0.6),
  [0, 1, 2].map(i => g(rect(106, 222 - i * 24, 142, 24, ['#a9bfe0', '#f3c1a6', '#fbf2e6'][i], 9), line(`M118,${234 - i * 24} h92`, ['#91a9cf', '#e2a07e', '#e0cfb9'][i], 3))), place(322, 246, 1, 0, rect(-34, -72, 68, 72, '#8fae9f', 8), rect(-24, -54, 48, 30, '#fffaf0', 3), P.heart(0, -36, 0.8)), toy(410, 244, 470, 172, 0),
  place(160, 346, 1, 0, path('M-50,-34 H50 L40,0 H-40Z', '#7f9cc4'), oval(0, -34, 50, 11, '#a9bfe0'), glim(0.7, 1, 1.2, 0, oval(0, -33, 42, 8, '#dff2fb'))), place(290, 346, 1, 0, path('M-50,-34 H50 L40,0 H-40Z', '#e58a9b'), oval(0, -34, 50, 11, '#f3b3bd'), [[-22, -36], [-8, -40], [8, -39], [22, -35], [0, -34]].map(([x, y]) => circle(x, y, 7, '#b57b52'))), place(420, 346, 1, 0, rect(-40, -50, 80, 50, '#f0c26c', 8), rect(-40, -34, 80, 6, '#e0ad52'), rect(-18, -24, 36, 14, '#fffaf0', 3)),
  cat({ at: [632, 196], s: 1.16, eyes: 'happy', mouth: 'smile', tilt: -4 }), glim(0.2, 1, 1, 0, P.spark(540, 130, 1.4, '#f0b64a')), glim(0.2, 1, 1.2, 0.6, P.spark(730, 150, 1.1, '#f0b64a')), P.vignette(),
];
const r4 = () => [ // 놀이형
  P.room({ wall: '#dfe3f0', floor: '#c99a70', horizon: 320 }), P.pane(300, 40, 150, 120, { sky: 'dawn', view: P.moon(400, 90, 14) }), P.rug(420, 400, 700, 110, '#f0c9bd'),
  // 2층 상자 집
  rect(60, 250, 250, 170, fade([[0, '#d6a574'], [1, '#bb8656']]), 4), rect(84, 116, 200, 138, fade([[0, '#dfb284'], [1, '#c99768']]), 4), path('M66,120 L184,46 L302,120Z', '#c07f58'), path('M66,120 L184,46 L302,120 L290,126 L184,62 L78,126Z', '#a9683f'), circle(184, 184, 40, '#7a4e33'), circle(184, 184, 40, 'none', { stroke: '#a9774c', 'stroke-width': 6 }), path('M130,420 V346 A44,44 0 0 1 218,346 V420Z', '#7a4e33'), rect(238, 300, 48, 40, '#7a4e33', 4), line('M262,300 V340 M238,320 H286', '#d6a574', 5), rect(60, 250, 250, 9, '#f0d9ae'), pawPrint(184, 96, 1, '#fff2de'),
  person({ ...BUTLER, at: [648, 176], s: 0.98, turn: -0.5, eyes: 'happy', mouth: 'grin', wear: 'hoodie', color: '#e9b45f', left: { to: [-88, 84], hand: 'fist', bend: -1 }, legs: { color: '#6d88b5' } }), sway(4, 0.8, 562, 258, 0, toy(562, 258, 470, 96, 0)),
  bob(16, 12, 0.7, 0, cat({ at: [452, 236], s: 0.98, pose: 'leap', flipped: true, r: 10, eyes: 'wide', mouth: 'talk' })), [[320, 176], [300, 206], [322, 236]].map(([x, y], i) => glim(0, 0.9, 0.7, i * 0.2, line(`M${x},${y} l-30,-7`, '#ffffff', 5))), P.vignette(),
];

export default {
  'cat-butler-00': cover, 'cat-butler-01': s1, 'cat-butler-02': s2, 'cat-butler-03': s3, 'cat-butler-04': s4, 'cat-butler-05': s5, 'cat-butler-06': s6, 'cat-butler-07': s7, 'cat-butler-08': s8,
  'cat-butler-r1': r1, 'cat-butler-r2': r2, 'cat-butler-r3': r3, 'cat-butler-r4': r4,
};
