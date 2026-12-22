// 그림에 놓는 물건과 배경 조각. 별말이 없으면 (x, y)는 물건의 아래쪽 가운데다.
import {
  H, W, bob, circle, clip, dark, el, fade, fall, g, glim, glow, halo, light, line, mix, move, oval, path, place, pulse, rect, spin, sway,
} from './kit.js';

// ── 하늘과 창 ──────────────────────────────────────────
export const SKY = {
  day: ['#bfe3f5', '#eaf6f2'], spring: ['#cfe8f7', '#fdeef0'], dusk: ['#f7a98b', '#fbdcae'], sunset: ['#c86b8f', '#ffc58f'], night: ['#1f2550', '#4a4a86'],
  dawn: ['#7f86b8', '#f6c9b7'], rain: ['#6c7a92', '#a9b4bf'], rainNight: ['#262c49', '#4c5576'], snow: ['#cdd9ec', '#f3f5fb'], snowNight: ['#27305a', '#6672a3'], autumn: ['#f2b98f', '#fbe7c6'],
};
export const sky = (kind, x = 0, y = 0, w = W, h = H) => rect(x, y, w, h, fade([[0, SKY[kind][0]], [1, SKY[kind][1]]]));

const spread = (n, seed = 7) => Array.from({ length: n }, (_, i) => {
  const a = Math.abs(Math.sin((i + 1) * 12.9898 + seed) * 43758.5453) % 1;
  const b = Math.abs(Math.sin((i + 1) * 78.233 + seed * 1.7) * 24634.6345) % 1;
  const c = Math.abs(Math.sin((i + 1) * 39.425 + seed * 2.3) * 13758.123) % 1;
  return [a, b, c];
});
export const stars = (n, x, y, w, h, seed = 3) => spread(n, seed).map(([a, b, c], i) =>
  (i % 4 ? circle(x + a * w, y + b * h, 0.9 + c * 1.3, '#fff6d8', { opacity: 0.55 + c * 0.4 }) : glim(0.25, 1, 1.4 + c, a * 2, circle(x + a * w, y + b * h, 1.8, '#fff6d8'))));
export const moon = (x, y, r = 26, full = true) => g(halo(x, y, r * 2.8, '#fff0c4', 0.5), circle(x, y, r, '#fff3cf'), full ? [circle(x - r * 0.3, y - r * 0.2, r * 0.18, '#f1dca6'), circle(x + r * 0.28, y + r * 0.3, r * 0.24, '#f1dca6')] : circle(x + r * 0.42, y - r * 0.18, r * 0.86, '#2b3262'));
export const cloud = (x, y, s = 1, color = '#ffffff', opacity = 0.9) => el('g', { opacity }, bob(9, 0, 6, x % 5, place(x, y, s, 0, path('M-52,0 C-66,-18 -42,-32 -30,-24 C-24,-46 10,-48 18,-28 C34,-38 58,-22 50,0 C48,8 -46,8 -52,0Z', color))));
export const city = (x, y, w, tall, color, lit, seed = 5) => {
  let at = x;
  const out = [];
  spread(40, seed).forEach(([a, b, c]) => {
    const bw = 26 + a * 34;
    if (at + bw > x + w) return;
    const bh = tall * (0.4 + b * 0.6);
    out.push(rect(at, y - bh, bw, bh, color));
    if (lit) for (let row = 10; row < bh - 8; row += 14) for (let col = 6; col < bw - 7; col += 11) if ((Math.sin(row * 3.1 + col * 7.7 + a * 90) + 1) / 2 > 0.52) out.push(rect(at + col, y - bh + row, 5, 7, lit, 1, { opacity: 0.5 + c * 0.5 }));
    at += bw + 2;
  });
  return out;
};
export const rain = (x, y, w, h, n = 26, color = '#dfeaf5') => clip(rect(x, y, w, h, '#fff'), spread(n, 11).map(([a, b, c]) =>
  fall({ x: -14, y: h + 40, o: 0.65 }, 0.7 + c * 0.5, b * 1.3, line(`M${x + a * (w + 20)},${y - 30} l-4,20`, color, 1.6))));
export const snow = (x, y, w, h, n = 26, o = 0.95) => clip(rect(x, y, w, h, '#fff'), spread(n, 17).map(([a, b, c]) =>
  fall({ x: (c - 0.5) * 60, y: h + 16, o }, 5 + c * 4, b * 9, circle(x + a * w, y - 8, 1.6 + c * 2.6, '#ffffff'))));
const PETAL = 'M0,-6 C5,-5 6,2 0,7 C-6,2 -5,-5 0,-6Z';
export const petals = (n = 12, { x = 0, y = -20, w = W, h = H, color = '#f9b9cb', s = 1, seed = 23 } = {}) => spread(n, seed).map(([a, b, c], i) =>
  fall({ x: -60 - c * 90, y: h + 30, turn: 260 + c * 300, o: 0.95, at: [x + 40 + a * w, y + (b - 0.2) * 40] }, 6 + c * 5, b * 11,
    place(x + 40 + a * w, y + (b - 0.2) * 40 + (i % 3) * h * 0.22, s * (0.8 + c * 0.7), a * 180, path(PETAL, i % 3 ? color : light(color, 0.45)))));
export const leaves = (n = 8, box = {}) => petals(n, { color: '#e07b3f', s: 1.3, seed: 31, ...box });

/** 창. view에 창밖 그림을 넣는다. (x, y)는 왼쪽 위. */
export function pane(x, y, w, h, { sky: kind = 'day', view = '', frame = '#fff8ec', cols = 2, rows = 1, curtain, sill = true } = {}) {
  const bars = [];
  for (let i = 1; i < cols; i += 1) bars.push(rect(x + (w / cols) * i - 3, y, 6, h, frame));
  for (let i = 1; i < rows; i += 1) bars.push(rect(x, y + (h / rows) * i - 3, w, 6, frame));
  const cloth = side => path(side < 0 ? `M${x - 22},${y - 14} H${x + w * 0.2} C${x + w * 0.17},${y + h * 0.5} ${x + w * 0.06},${y + h * 0.7} ${x + w * 0.1},${y + h + 26} H${x - 22}Z` : `M${x + w + 22},${y - 14} H${x + w * 0.8} C${x + w * 0.83},${y + h * 0.5} ${x + w * 0.94},${y + h * 0.7} ${x + w * 0.9},${y + h + 26} H${x + w + 22}Z`, curtain);
  return g(
    rect(x - 9, y - 9, w + 18, h + 18, dark(frame, 0.12), 5),
    clip(rect(x, y, w, h, '#fff', 2), sky(kind, x, y, w, h), view),
    bars, rect(x, y, w, h, 'none', 2, { stroke: frame, 'stroke-width': 7 }),
    path(`M${x + w * 0.1},${y + h} L${x + w * 0.42},${y} H${x + w * 0.54} L${x + w * 0.22},${y + h}Z`, '#ffffff', { opacity: 0.13 }),
    sill ? rect(x - 16, y + h + 6, w + 32, 11, frame, 4) : '',
    curtain ? [sway(0.7, 3.4, x, y - 14, 0, cloth(-1)), sway(0.7, 3.4, x + w, y - 14, 1.1, cloth(1)), rect(x - 34, y - 21, w + 68, 7, dark(frame, 0.35), 3)] : '',
  );
}

// ── 방 ─────────────────────────────────────────────────
export function room({ wall = '#f8e9d6', floor = '#d9ab7f', horizon = 312, trim = '#fff7ea', night, planks = true } = {}) {
  return g(
    rect(0, 0, W, horizon, fade([[0, light(wall, 0.12)], [1, dark(wall, 0.05)]])),
    rect(0, horizon, W, H - horizon, fade([[0, dark(floor, 0.08)], [1, light(floor, 0.1)]])),
    planks ? line([0.24, 0.52, 0.84].map(t => `M0,${horizon + (H - horizon) * t} H${W}`).join(' '), dark(floor, 0.14), 1.6, { opacity: 0.55 }) : '',
    rect(0, horizon - 9, W, 11, trim),
    night ? rect(0, 0, W, H, '#1d1b45', 0, { opacity: night }) : '',
  );
}
/** 방 전체에 얹는 빛. 밤에는 어둡게, 등불 자리만 밝게 */
export const mood = (color, alpha) => rect(0, 0, W, H, color, 0, { opacity: alpha });
export const vignette = (color = '#3a1d3c', alpha = 0.34) => rect(0, 0, W, H, glow([[0, color, 0], [0.62, color, 0], [1, color, alpha]], 0.5, 0.46, 0.72));
export const beam = (x, y, w, h, slope = -90, color = '#fff3cf', alpha = 0.4) =>
  path(`M${x},${y} H${x + w} L${x + w + slope},${y + h} H${x + slope}Z`, fade([[0, color, alpha], [1, color, 0]]));
export const rug = (x, y, w, h, color = '#e9b8bd') => g(oval(x, y, w / 2, h / 2, color), oval(x, y, w / 2 - 14, h / 2 - 7, 'none', { stroke: light(color, 0.5), 'stroke-width': 3 }));

// 한옥
export const lattice = (x, y, w, h, { lit = '#fff2d0', wood = '#8c5a41', cols = 4, rows = 5 } = {}) => g(
  rect(x, y, w, h, lit, 2),
  line([...Array(cols - 1)].map((_, i) => `M${x + (w / cols) * (i + 1)},${y} v${h}`).join(' ') + [...Array(rows - 1)].map((_, i) => `M${x},${y + (h / rows) * (i + 1)} h${w}`).join(' '), wood, 2.6, { opacity: 0.75 }),
  rect(x, y, w, h, 'none', 2, { stroke: wood, 'stroke-width': 8 }));
export const pillar = (x, y1, y2, w = 26, color = '#8f4c3c') => g(rect(x - w / 2, y1, w, y2 - y1, fade([[0, dark(color, 0.18)], [0.35, light(color, 0.14)], [1, dark(color, 0.24)]], 1, 0)), rect(x - w / 2 - 5, y2 - 12, w + 10, 14, '#b9aa9c', 3));
export const lintel = (y, h = 34, color = '#8f4c3c') => g(rect(0, y, W, h, fade([[0, light(color, 0.08)], [1, dark(color, 0.22)]])), rect(0, y + h - 9, W, 9, '#4f7f78'), [...Array(17)].map((_, i) => circle(i * 50 + 6, y + h - 4.5, 3.4, i % 2 ? '#f0c26c' : '#e8879b')));
export const eaves = (y, color = '#4f5876') => g(
  path(`M-20,${y} H820 V${y - 60} H-20Z`, color), [...Array(28)].map((_, i) => g(rect(i * 30 - 12, y - 60, 15, 60, dark(color, 0.18)), circle(i * 30 - 4.5, y, 10, light(color, 0.18)), circle(i * 30 - 4.5, y, 5, dark(color, 0.16)))), rect(-20, y + 9, 840, 12, '#8f4c3c'), [...Array(20)].map((_, i) => rect(i * 42 + 4, y + 21, 14, 12, '#a86149', 2)));
export const lantern = (x, y, s = 1, delay = 0, lit = 0.75) => sway(3.4, 2.3, x, y, delay, place(x, y, s, 0,
  line('M0,0 V26', '#6d3b34', 2.4), lit ? halo(0, 64, 84, '#ffc66b', lit * 0.75) : '',
  rect(-15, 24, 30, 8, '#c99b46', 3), path('M-23,32 H23 L25,64 H-25Z', '#df4f5c'), path('M-25,64 H25 L22,98 H-22Z', '#3f6fae'),
  path('M-8,32 H8 L9,98 H-9Z', '#fff1c9', { opacity: lit ? 0.42 : 0.18 }), rect(-15, 97, 30, 7, '#c99b46', 3), line('M0,104 V122 M-5,104 V117 M5,104 V117', '#d8475a', 2.6)));
export const cluster = (x, y, r, seed = 1, color = '#f7b3c6') => spread(Math.round(r / 5), seed).map(([a, b, c], i) =>
  circle(x + Math.cos(a * 6.28) * r * Math.sqrt(b), y + Math.sin(a * 6.28) * r * 0.72 * Math.sqrt(b), r * (0.26 + c * 0.24), i % 3 === 0 ? light(color, 0.45) : i % 3 === 1 ? color : dark(color, 0.07)));
export const branch = (x, y, s = 1, r = 0, seed = 2, color) => place(x, y, s, r, sway(1.6, 3.6, 0, 0, seed, 
  path('M0,-7 C60,-4 110,14 176,4 C200,0 220,-12 240,-26 C222,-4 204,10 180,13 C150,18 130,16 108,14 C130,28 150,48 158,72 C138,44 108,22 66,12 C40,8 20,9 0,9Z', '#6b4038'),
  [[60, 2, 34], [112, -10, 38], [168, -4, 40], [222, -26, 34], [146, 52, 32], [100, 22, 26], [200, 14, 26]].map(([cx, cy, cr], i) => cluster(cx, cy, cr, seed + i * 3, color))));
export const tree = (x, y, s = 1, color = '#f7b3c6', seed = 4) => place(x, y, s, 0,
  path('M-13,0 C-8,-50 -14,-90 -34,-128 L-24,-134 C-10,-112 -4,-100 0,-90 C4,-110 16,-128 32,-140 L40,-132 C20,-104 12,-60 14,0Z', '#6b4038'),
  sway(0.9, 3.8, 0, -60, seed, [[-44, -140, 52], [6, -172, 62], [52, -138, 52], [-8, -122, 46], [30, -108, 34], [-66, -112, 32], [74, -110, 32]].map(([cx, cy, r], i) => cluster(cx, cy, r, seed + i * 5, color))));
export const hills = (y, colors = ['#b9cbe0', '#9fb9c9']) => g(path(`M0,${y} C90,${y - 60} 160,${y - 74} 250,${y - 26} C330,${y - 84} 440,${y - 96} 540,${y - 30} C620,${y - 70} 720,${y - 66} 800,${y - 20} V${H} H0Z`, colors[0]), path(`M0,${y + 16} C120,${y - 20} 220,${y - 16} 330,${y + 10} C460,${y - 30} 620,${y - 26} 800,${y + 14} V${H} H0Z`, colors[1]));
export const hanok = (x, y, s = 1, lit = true) => place(x, y, s, 0,
  rect(-120, -74, 240, 74, '#f4e4cb'), [-116, -58, 0, 58, 116].map(px => rect(px - 6, -76, 12, 76, '#8f4c3c')), [-100, -43, 14, 71].map(lx => lattice(lx, -62, 32, 50, { cols: 3, rows: 4, lit: lit ? '#ffe3a1' : '#e8dfd2' })),
  path('M-168,-70 C-130,-84 -110,-104 -96,-128 H96 C110,-104 130,-84 168,-70 C120,-80 -120,-80 -168,-70Z', '#4f5876'), rect(-100, -136, 200, 10, '#3f4763', 4), rect(-136, 0, 272, 9, '#b9aa9c', 2));

// ── 가구 ───────────────────────────────────────────────
/** 앞에서 본 식탁. y는 윗면 높이. 뒤에 앉은 사람의 아래쪽을 가린다. */
export const table = (x, y, w, color = '#b57b52', h = H - y, legsOnly = false) => g(
  legsOnly ? [rect(x - w / 2 + 16, y + 10, 16, h, dark(color, 0.2), 3), rect(x + w / 2 - 32, y + 10, 16, h, dark(color, 0.2), 3)] : rect(x - w / 2 + 10, y + 12, w - 20, h, fade([[0, dark(color, 0.3)], [1, dark(color, 0.16)]]), 4),
  rect(x - w / 2, y - 6, w, 24, dark(color, 0.12), 9), rect(x - w / 2, y - 10, w, 19, fade([[0, light(color, 0.26)], [1, color]]), 9));
/** 위에서 비스듬히 본 상 */
export const lowTable = (x, y, w, d, color = '#a86a47') => g(oval(x, y + d / 2 + 16, w * 0.52, d * 0.3, '#3a1d3c', { opacity: 0.18 }), rect(x - w / 2 + 22, y + d * 0.4, 18, d * 0.42, dark(color, 0.3), 6), rect(x + w / 2 - 40, y + d * 0.4, 18, d * 0.42, dark(color, 0.3), 6), rect(x - w / 2, y - d / 2 + 9, w, d, dark(color, 0.26), d * 0.36), rect(x - w / 2, y - d / 2, w, d, fade([[0, light(color, 0.24)], [1, color]]), d * 0.36));
export const chair = (x, y, s = 1, color = '#c78e5f', cushion) => place(x, y, s, 0, line('M-26,0 V-64 M26,0 V-64', dark(color, 0.22), 8), rect(-32, -72, 64, 13, color, 5), cushion ? rect(-29, -81, 58, 12, cushion, 6) : '', line('M-27,-72 V-150 M27,-72 V-150', color, 8), rect(-32, -156, 64, 24, light(color, 0.12), 8), rect(-28, -118, 56, 9, color, 4));
export const cushion = (x, y, s = 1, color = '#e58a9b') => place(x, y, s, 0, oval(0, 2, 47, 14, '#3a1d3c', { opacity: 0.16 }), path('M-44,-7 C-30,-17 30,-17 44,-7 C48,4 32,11 0,11 C-32,11 -48,4 -44,-7Z', color), oval(0, -7, 33, 6.6, light(color, 0.3)), circle(0, -7, 2.8, dark(color, 0.2)));
export const sofa = (x, y, w = 330, color = '#8fae9f') => g(
  rect(x - w / 2 + 10, y - 142, w - 20, 104, fade([[0, light(color, 0.12)], [1, dark(color, 0.08)]]), 24), line(`M${x},${y - 134} V${y - 64}`, dark(color, 0.16), 3),
  rect(x - w / 2 + 18, y - 72, w - 36, 42, light(color, 0.2), 12), line(`M${x},${y - 70} V${y - 34}`, dark(color, 0.14), 3), rect(x - w / 2 + 8, y - 36, w - 16, 26, dark(color, 0.12), 8),
  rect(x - w / 2 - 8, y - 104, 40, 92, dark(color, 0.04), 18), rect(x + w / 2 - 32, y - 104, 40, 92, dark(color, 0.1), 18), rect(x - w / 2 + 14, y - 11, 14, 14, '#6d4738', 3), rect(x + w / 2 - 28, y - 11, 14, 14, '#6d4738', 3));
/** 앉은 사람의 무릎 아래. (x, y)는 허벅지 윗선의 가운데 */
export const lap = (x, y, s = 1, color = '#5c5570', shoe = '#4a3442') => place(x, y, s, 0, line('M-34,58 V120 M34,58 V120', dark(color, 0.16), 38), path('M-54,8 C-56,-18 -24,-22 0,-16 C24,-22 56,-18 54,8 C64,40 62,62 50,72 C38,78 22,76 14,66 L4,24 H-4 L-14,66 C-22,76 -38,78 -50,72 C-62,62 -64,40 -54,8Z', color), line('M0,-10 V26', dark(color, 0.2), 3), path('M-56,116 h42 v18 h-50 q0,-12 8,-18Z M14,116 h42 q8,6 8,18 h-50Z', shoe));
export const pillow = (x, y, s = 1, color = '#f3c1a6', r = 0) => place(x, y, s, r, path('M-30,-26 C-10,-32 10,-32 30,-26 C35,-8 35,8 30,26 C10,31 -10,31 -30,26 C-35,8 -35,-8 -30,-26Z', color), line('M-18,-12 Q0,-4 18,-12', dark(color, 0.12), 2.6));
export const bed = (x, y, w = 420, color = '#9fb4d8', head = '#b57b52') => g(rect(x - w / 2 - 14, y - 176, 24, 176, head, 8), rect(x - w / 2, y - 62, w, 50, light(color, 0.55), 12), path(`M${x - w / 2 + 120},${y - 84} C${x},${y - 104} ${x + w / 2 - 50},${y - 98} ${x + w / 2 + 6},${y - 78} V${y - 8} H${x - w / 2 + 116}Z`, color), line(`M${x - w / 2 + 126},${y - 66} C${x},${y - 84} ${x + w / 2 - 60},${y - 80} ${x + w / 2},${y - 62}`, light(color, 0.5), 8), rect(x - w / 2 - 2, y - 14, w + 8, 14, dark(head, 0.1), 5));
export const shelf = (x, y, w, items = '', color = '#b57b52') => g(rect(x, y, w, 9, color, 3), rect(x + 12, y + 9, 7, 13, dark(color, 0.2)), rect(x + w - 19, y + 9, 7, 13, dark(color, 0.2)), items);
export const books = (x, y, list = ['#e58a9b', '#7f9cc4', '#f0c26c', '#8fae9f'], tall = 38) => { let at = x; return list.map((c, i) => { const w = 9 + (i * 5) % 7; const h = tall - (i * 7) % 13; const out = g(rect(at, y - h, w, h, c, 1.5), rect(at, y - h + 6, w, 3, light(c, 0.5))); at += w + 1; return out; }); };
export const plant = (x, y, s = 1, pot = '#e2a07e', leaf = '#6fa582') => place(x, y, s, 0, sway(1.6, 3, 0, -34, x % 3, [[-34, -84, -24], [-18, -108, -12], [4, -116, 4], [24, -102, 16], [38, -76, 32]].map(([lx, ly, r], i) => el('g', { transform: `rotate(${r * 0.4} 0 -30)` }, path(`M0,-34 C${lx - 14},${ly + 30} ${lx - 12},${ly} ${lx},${ly - 10} C${lx + 12},${ly + 4} ${lx + 10},${ly + 34} 0,-34Z`, i % 2 ? leaf : dark(leaf, 0.12))))), path('M-24,-38 H24 L18,0 H-18Z', pot), rect(-27, -42, 54, 10, light(pot, 0.16), 4));
export const vase = (x, y, s = 1, flower = '#f39db0', color = '#dfe8ef') => place(x, y, s, 0, sway(1.8, 2.8, 0, -36, 0, line('M0,-34 C-4,-56 -14,-70 -20,-82 M0,-34 C2,-60 2,-76 4,-94 M0,-34 C6,-54 16,-64 24,-74', '#6fa582', 3), [[-21, -86, 11], [4, -100, 13], [26, -78, 11]].map(([a, b, r]) => g(circle(a, b, r, flower), circle(a - r * 0.2, b - r * 0.2, r * 0.5, light(flower, 0.45))))), path('M-13,-40 H13 C10,-28 19,-22 17,-8 C16,0 -16,0 -17,-8 C-19,-22 -10,-28 -13,-40Z', color));
export const lamp = (x, y, s = 1, color = '#f6d79a', on = 0.8) => place(x, y, s, 0, on ? halo(0, -84, 130, '#ffd98c', on * 0.7) : '', rect(-3, -66, 6, 62, '#8a6552'), oval(0, -3, 21, 5, '#8a6552'), path('M-20,-110 H20 L33,-64 H-33Z', color), path('M-20,-110 H20 L22,-102 H-22Z', dark(color, 0.1)));
export const pendant = (x, y, s = 1, color = '#e2725b', on = 0.7) => g(line(`M${x},0 V${y - 24 * s}`, '#6d4738', 2.4), place(x, y, s, 0, on ? halo(0, 26, 150, '#ffd98c', on * 0.62) : '', path('M-12,-24 H12 C30,-20 42,-4 44,12 H-44 C-42,-4 -30,-20 -12,-24Z', color), oval(0, 12, 26, 6, '#fff1c4')));
export const fridge = (x, y, s = 1, color = '#e8f0ee', notes = '') => place(x, y, s, 0, rect(-52, -240, 104, 240, color, 12), rect(24, -240, 28, 240, dark(color, 0.08), 12), rect(-52, -156, 104, 4, dark(color, 0.18)), rect(-42, -196, 6, 32, dark(color, 0.34), 3), rect(-42, -142, 6, 44, dark(color, 0.34), 3), notes);
export const counter = (x, y, w, { top = '#f3ead9', body = '#8fae9f', h = H - y } = {}) => { const n = Math.max(1, Math.round(w / 96)); return g(rect(x, y, w, h, body), [...Array(n)].map((_, i) => g(rect(x + (w / n) * i + 7, y + 30, w / n - 14, h - 38, light(body, 0.14), 5), rect(x + (w / n) * (i + 0.5) - 14, y + 40, 28, 5, dark(body, 0.3), 2.5))), rect(x - 6, y - 4, w + 12, 20, top, 5), rect(x - 6, y + 11, w + 12, 5, dark(top, 0.16), 2)); };
export const tap = (x, y, s = 1, flow = true) => place(x, y, s, 0, line('M0,0 V-44 C0,-62 34,-62 34,-44 V-36', '#a9b6c0', 8), rect(-9, -8, 18, 8, '#8d9ba6', 3), flow ? glim(0.55, 0.95, 0.5, 0, rect(31, -34, 6, 34, '#cfeaf6', 3)) : '');
export const door = (x, y, w = 110, h = 230, color = '#c98f6b', knob = 1) => g(rect(x - w / 2 - 9, y - h - 9, w + 18, h + 9, dark(color, 0.24), 4), rect(x - w / 2, y - h, w, h, color, 2), rect(x - w / 2 + 14, y - h + 16, w - 28, h * 0.4, light(color, 0.14), 4), rect(x - w / 2 + 14, y - h * 0.5, w - 28, h * 0.42, light(color, 0.14), 4), circle(x + knob * (w / 2 - 11), y - h * 0.47, 5.5, '#f0cf84'));

// ── 작은 물건 ──────────────────────────────────────────
export const steam = (x, y, s = 1, color = '#ffffff') => [-9, 1, 11].map((dx, i) => glim(0.12, 0.72, 1.3 + i * 0.3, i * 0.6, bob(3, -7, 1.8, i * 0.5, place(x + dx * s, y, s, 0, line('M0,0 C-7,-9 7,-16 0,-27', color, 3.4)))));
export const mug = (x, y, s = 1, color = '#e58a9b', hot = true) => place(x, y, s, 0, hot ? steam(0, -30, 0.8) : '', line('M12,-20 C26,-22 26,-5 11,-7', dark(color, 0.12), 4.4), path('M-14,-26 H14 L12,-3 Q0,2 -12,-3Z', color), oval(0, -26, 14, 3.6, light(color, 0.4)), oval(0, -25.6, 11, 2.4, '#7a4a35'));
export const glass = (x, y, s = 1, drink = '#f6c26b') => place(x, y, s, 0, path('M-11,-32 H11 L8.6,0 H-8.6Z', '#e9f5fa', { opacity: 0.75 }), path('M-10,-22 H10 L8.4,-1.4 H-8.4Z', drink, { opacity: 0.85 }), line('M-6,-28 L-5,-6', '#ffffff', 2.2, { opacity: 0.8 }));
export const bowl = (x, y, s = 1, color = '#fbf4ea', food = '#fffdf6', hot) => place(x, y, s, 0, hot ? steam(0, -24, 0.9) : '', food ? oval(0, -20, 20, 7, food) : '', path('M-24,-19 H24 C23,-6 14,0 0,0 C-14,0 -23,-6 -24,-19Z', color), oval(0, -19, 24, 5.6, 'none', { stroke: dark(color, 0.12), 'stroke-width': 2 }), line('M-20,-11 Q0,-4 20,-11', '#6f8fc0', 2));
export const plate = (x, y, s = 1, food = '', color = '#fbf4ea') => place(x, y, s, 0, oval(0, 0, 34, 9, dark(color, 0.14)), oval(0, -2.4, 34, 9, color), oval(0, -3, 25, 6, dark(color, 0.05)), food);
export const banchan = (x, y, s = 1) => g(plate(x, y, s, [circle(-8, -7, 5, '#d8503f'), circle(0, -9, 6, '#e26a4d'), circle(8, -7, 5, '#d8503f')]), plate(x + 62 * s, y + 5, s * 0.9, [circle(-7, -7, 5, '#6fa04f'), circle(2, -8, 6, '#86b55f'), circle(9, -6, 4.6, '#5d9147')]), plate(x + 118 * s, y - 2, s * 0.86, [rect(-13, -12, 11, 8, '#f6cf6a', 2), rect(0, -13, 11, 8, '#f2c257', 2)]));
export const pot = (x, y, s = 1, color = '#6d5560', hot = true, soup = '#d8663f') => place(x, y, s, 0, hot ? steam(0, -40, 1.25) : '', rect(-52, -29, 14, 8, dark(color, 0.24), 4), rect(38, -29, 14, 8, dark(color, 0.24), 4), path('M-41,-36 H41 L36,-3 Q0,6 -36,-3Z', color), oval(0, -36, 41, 9.6, light(color, 0.18)), oval(0, -35.5, 35, 7.2, soup), circle(-12, -36, 4.6, '#fbe3a9'), circle(9, -34.6, 5.4, '#fff7ea'), circle(20, -37, 3.6, '#7fb069'));
export const dishes = (x, y, n = 5, s = 1) => place(x, y, s, 0, [...Array(n)].map((_, i) => g(oval((i % 2) * 5 - 2, -i * 9, 34 - (i % 3) * 3, 7.6, ['#fbf4ea', '#dfe8ef', '#f7ddd0'][i % 3]), oval((i % 2) * 5 - 2, -i * 9 - 2, 25 - (i % 3) * 3, 4.4, '#ffffff', { opacity: 0.6 }))), bowl(3, -n * 9 + 5, 0.92, '#a9c0dd', null));
export const bubbles = (x, y, n = 9, w = 70, seed = 9) => spread(n, seed).map(([a, b, c], i) => bob(0, -5 - c * 8, 1.4 + c, a * 2, g(circle(x + (a - 0.5) * w, y - b * 14, 4 + c * 8, '#ffffff', { opacity: 0.85 }), circle(x + (a - 0.5) * w - 2, y - b * 14 - 2, 1.8, i % 2 ? '#bfe3f5' : '#f6c6d8'))));
export const paper = (x, y, w, h, r = 0, { color = '#fffaf0', lines = 3, ink = '#c9b6ae', corner = true, art = '' } = {}) => place(x, y, 1, r, rect(-w / 2 + 3, -h / 2 + 4, w, h, '#3a1d3c', 2, { opacity: 0.15 }), rect(-w / 2, -h / 2, w, h, color, 2), corner ? path(`M${w / 2},${h / 2 - 12} V${h / 2} H${w / 2 - 12}Z`, dark(color, 0.12)) : '', [...Array(lines)].map((_, i) => line(`M${-w / 2 + w * 0.14},${-h / 2 + (h / (lines + 1)) * (i + 1)} h${w * (i === lines - 1 ? 0.42 : 0.7)}`, ink, Math.min(3, h * 0.05))), art);
export const envelope = (x, y, s = 1, r = 0, color = '#fbe9dc', seal = '#d8475a') => place(x, y, s, r, rect(-38, -25, 76, 50, color, 4), path('M-38,-23 L0,7 L38,-23', 'none', { stroke: dark(color, 0.18), 'stroke-width': 2.6 }), seal ? circle(0, 4, 7.4, seal) : '');
export const pen = (x, y, s = 1, r = 30, color = '#7d4767') => place(x, y, s, r, rect(-3, -46, 6, 40, color, 2), path('M-3,-6 L0,3 L3,-6Z', '#f0cf84'), rect(-3, -46, 6, 7, dark(color, 0.3), 2));
export const heart = (x, y, s = 1, color = '#ee6f86', r = 0) => place(x, y, s, r, path('M0,10 C-20,-4 -14,-18 -5,-16 C-1.6,-15.4 0,-12 0,-10 C0,-12 1.6,-15.4 5,-16 C14,-18 20,-4 0,10Z', color));
export const spark = (x, y, s = 1, color = '#fff0b8') => place(x, y, s, 0, path('M0,-13 C1.6,-3 3,-1.6 13,0 C3,1.6 1.6,3 0,13 C-1.6,3 -3,1.6 -13,0 C-3,-1.6 -1.6,-3 0,-13Z', color));
/** 말풍선. 글자 대신 줄로 말을 나타낸다. */
export const bubble = (x, y, w, h, { color = '#ffffff', tail = -1, lines = 2, ink = '#b9a5b5', art } = {}) => g(path(`M${x + 14},${y} H${x + w - 14} Q${x + w},${y} ${x + w},${y + 14} V${y + h - 14} Q${x + w},${y + h} ${x + w - 14},${y + h} ${tail > 0 ? `H${x + w - 22} l12,15 l-30,-15` : tail < 0 ? `H${x + 48} l-28,15 l10,-15` : ''} H${x + 14} Q${x},${y + h} ${x},${y + h - 14} V${y + 14} Q${x},${y} ${x + 14},${y}Z`, color), art ? move(x + w / 2, y + h / 2, art) : [...Array(lines)].map((_, i) => line(`M${x + 16},${y + (h / (lines + 1)) * (i + 1)} h${(w - 32) * (i === lines - 1 && lines > 1 ? 0.58 : 1)}`, ink, Math.min(4.6, h * 0.1))));
export const dots = (x, y, s = 1, color = '#b9a5b5') => [0, 1, 2].map(i => bob(0, -5 * s, 0.45, i * 0.28, circle(x + (i - 1) * 13 * s, y, 4.2 * s, color)));

const DIGIT = { 0: 'M1,0 H5 Q6,0 6,1 V9 Q6,10 5,10 H1 Q0,10 0,9 V1 Q0,0 1,0Z', 1: 'M1.4,2 L4,0 V10', 2: 'M0,1.6 Q0,0 2,0 H4 Q6,0 6,2.4 Q6,4 4.4,5.6 L0,10 H6', 3: 'M0,1 Q0.4,0 3,0 Q6,0 6,2.5 Q6,4.8 3,4.8 Q6,4.8 6,7.4 Q6,10 3,10 Q0.4,10 0,9', 4: 'M4.6,10 V0 L0,7 H6', 5: 'M5.6,0 H1 L0.6,4.4 Q2,3.6 3.4,3.8 Q6,4.2 6,7 Q6,10 3,10 Q0.8,10 0,8.8', 6: 'M5,0 Q0,2 0,7 Q0,10 3,10 Q6,10 6,7 Q6,4.4 3,4.4 Q0.6,4.4 0,7', 7: 'M0,0 H6 L2.4,10', 8: 'M3,4.7 Q0.4,4.4 0.4,2.3 Q0.4,0 3,0 Q5.6,0 5.6,2.3 Q5.6,4.4 3,4.7 Q0,5 0,7.4 Q0,10 3,10 Q6,10 6,7.4 Q6,5 3,4.7', 9: 'M1,10 Q6,8 6,3 Q6,0 3,0 Q0,0 0,3 Q0,5.6 3,5.6 Q5.4,5.6 6,3' };
/** 글꼴 없이 그리는 숫자. (x, y)는 왼쪽 위 */
export function digits(text, x, y, h, color, weight = 0.14) {
  let at = 0;
  const k = h / 10;
  return place(x, y, k, 0, [...String(text)].map(ch => {
    const here = at;
    at += ch === ':' ? 4 : ch === '/' ? 8 : 8.4;
    if (ch === ':') return [circle(here + 1, 3, 0.95, color), circle(here + 1, 7.4, 0.95, color)];
    if (ch === '/') return line(`M${here + 5},0 L${here + 1},10`, color, 10 * weight);
    return move(here, 0, line(DIGIT[ch], color, 10 * weight));
  }));
}
export const clock = (x, y, r, hour, minute, { face = '#fffaf0', rim = '#8a5a44', tick = true } = {}) => g(circle(x, y, r + 5, rim), circle(x, y, r, face), [...Array(12)].map((_, i) => el('rect', { x: x - 1.4, y: y - r + 4, width: 2.8, height: i % 3 ? 5 : 9, fill: '#a58d86', transform: `rotate(${i * 30} ${x} ${y})` })),
  el('g', { transform: `rotate(${(hour % 12) * 30 + minute / 2} ${x} ${y})` }, line(`M${x},${y} v${-r * 0.48}`, '#44283c', Math.max(3, r * 0.11))), el('g', { transform: `rotate(${minute * 6} ${x} ${y})` }, line(`M${x},${y} v${-r * 0.72}`, '#44283c', Math.max(2.2, r * 0.08))),
  tick ? spin(8, x, y, 0, line(`M${x},${y + r * 0.14} v${-r * 0.86}`, '#d8475a', 1.6)) : '', circle(x, y, 3, '#44283c'));
/** 벽에 걸거나 세운 달력. marks: { 칸 번호: 색 또는 'x' } */
export function calendar(x, y, w, h, { marks = {}, r = 0, head = '#e2725b', cols = 7, rows = 4, color = '#fffaf0' } = {}) {
  const cw = (w - 16) / cols;
  const ch = (h - h * 0.24 - 10) / rows;
  const cells = [];
  for (let i = 0; i < cols * rows; i += 1) {
    const cx = -w / 2 + 8 + (i % cols) * cw;
    const cy = -h / 2 + h * 0.24 + 4 + Math.floor(i / cols) * ch;
    cells.push(rect(cx + 1.4, cy + 1.4, cw - 2.8, ch - 2.8, i % 7 === 0 ? '#fbe4df' : '#f1e7dc', 2));
    const mark = marks[i];
    if (!mark) continue;
    const [mx, my, mr] = [cx + cw / 2, cy + ch / 2, Math.min(cw, ch) * 0.34];
    cells.push(mark === 'x' ? line(`M${mx - mr},${my - mr} L${mx + mr},${my + mr} M${mx + mr},${my - mr} L${mx - mr},${my + mr}`, '#d8475a', 2.6) : mark === 'heart' ? heart(mx, my + mr * 0.2, mr / 13) : mark === 'ring' ? circle(mx, my, mr, 'none', { stroke: '#d8475a', 'stroke-width': 2.6 }) : g([0, 1, 2, 3, 4].map(k => circle(mx + Math.cos(k * 1.256 - 1.57) * mr * 0.62, my + Math.sin(k * 1.256 - 1.57) * mr * 0.62, mr * 0.46, mark)), circle(mx, my, mr * 0.34, '#fff1c4')));
  }
  return place(x, y, 1, r, rect(-w / 2 + 4, -h / 2 + 5, w, h, '#3a1d3c', 5, { opacity: 0.15 }), rect(-w / 2, -h / 2, w, h, color, 5), path(`M${-w / 2},${-h / 2 + h * 0.2} V${-h / 2 + 5} q0,-5 5,-5 H${w / 2 - 5} q5,0 5,5 V${-h / 2 + h * 0.2}Z`, head), [-0.3, -0.1, 0.1, 0.3].map(t => rect(w * t - 2, -h / 2 - 5, 4, 11, '#8a6d74', 2)), rect(-w * 0.16, -h / 2 + h * 0.08, w * 0.32, h * 0.05, light(head, 0.6), 2), cells);
}
export const box = (x, y, w, h, { color = '#d6a574', tape = '#f0d9ae', open = false } = {}) => g(oval(x, y, w * 0.54, 8, '#3a1d3c', { opacity: 0.16 }), rect(x - w / 2, y - h, w, h, fade([[0, color], [1, dark(color, 0.12)]]), 3), open ? [path(`M${x - w / 2},${y - h} l-22,-20 h${w * 0.4} l16,20Z`, light(color, 0.1)), path(`M${x + w / 2},${y - h} l22,-20 h${-w * 0.4} l-16,20Z`, light(color, 0.1))] : [rect(x - w * 0.09, y - h, w * 0.18, h * 0.36, tape), rect(x - w / 2, y - h, w, 5, light(color, 0.24))], line(`M${x + w * 0.2},${y - 13} h${w * 0.18}`, dark(color, 0.3), 3));
export const suitcase = (x, y, s = 1, color = '#e2725b') => place(x, y, s, 0, line('M-13,-98 V-132 H13 V-98', '#8d8790', 5), rect(-34, -100, 68, 94, color, 11), line('M-16,-90 V-16 M0,-90 V-16 M16,-90 V-16', dark(color, 0.16), 3.6), rect(-34, -58, 68, 7, light(color, 0.2)), circle(-22, -3, 6, '#4a3442'), circle(22, -3, 6, '#4a3442'));
export const umbrella = (x, y, s = 1, r = 0, color = '#5f8fbf') => place(x, y, s, r, line('M0,-6 V104 q0,12 -11,10', '#6d4738', 4.6), path('M-78,0 C-70,-60 70,-60 78,0 C64,-13 48,-13 38,0 C26,-13 10,-13 0,0 C-10,-13 -26,-13 -38,0 C-48,-13 -64,-13 -78,0Z', color), path('M-38,0 C-32,-42 -10,-52 0,-52 C10,-52 32,-42 38,0 C26,-13 10,-13 0,0 C-10,-13 -26,-13 -38,0Z', light(color, 0.18)));
export const closedUmbrella = (x, y, s = 1, r = 0, color = '#5f8fbf') => place(x, y, s, r, line('M0,-4 V-20 q0,-12 11,-10', '#6d4738', 4.6), path('M-9,0 C-14,40 -5,84 0,98 C5,84 14,40 9,0Z', color), line('M0,96 V110', '#6d4738', 3.4), line('M-7,26 H7', light(color, 0.4), 4));
export const cake = (x, y, s = 1, lit = true, cut = false) => place(x, y, s, 0, oval(0, 0, 62, 12, '#dfe8ef'), oval(0, -4, 62, 12, '#fbf4ea'), path(`M-44,-46 V-8 Q0,8 ${cut ? '14,-2 L10,-44' : '44,-8 V-46'}Z`, '#fff4e2'), line(`M-44,-26 Q0,-14 ${cut ? 11 : 44},${cut ? -20 : -26}`, '#ee8fa3', 6), oval(0, -46, 44, 11, '#fffaf2'), [-32, -16, 0, 16, 32].map((cx, i) => circle(cx, -48 + (i % 2) * 4, 7, i % 2 ? '#ffffff' : '#f7c3cf')), cut ? path('M0,-46 L46,-52 L46,-8 L10,2Z', '#f5ddc4', { opacity: 0 }) : '', [-20, 20].map(cx => g(circle(cx, -56, 6.6, '#e24b5e'), line(`M${cx},-62 l3,-5`, '#6fa582', 2.4))), lit ? [rect(-2.6, -82, 5.2, 28, '#9fc3ea', 2), halo(0, -92, 70, '#ffd06b', 0.75), pulse(1.16, 0.36, 0, -84, 0, path('M0,-104 C8,-94 6,-84 0,-83 C-6,-84 -8,-94 0,-104Z', '#ffb648'), path('M0,-96 C4,-91 3,-85 0,-84 C-3,-85 -4,-91 0,-96Z', '#fff3c4'))] : '');
export const candle = (x, y, s = 1, h = 40) => place(x, y, s, 0, halo(0, -h - 12, 96, '#ffc765', 0.7), oval(0, 0, 19, 5, '#c99b46'), rect(-7, -h, 14, h, '#fff4dc', 3), path(`M-7,${-h + 2} q3,10 1,16 h-1Z`, '#f3dfb8'), pulse(1.15, 0.33, 0, -h - 2, x % 1, path(`M0,${-h - 24} C8,${-h - 12} 6,${-h - 3} 0,${-h - 2} C-6,${-h - 3} -8,${-h - 12} 0,${-h - 24}Z`, '#ffb24a'), path(`M0,${-h - 15} C4,${-h - 9} 3,${-h - 4} 0,${-h - 3} C-3,${-h - 4} -4,${-h - 9} 0,${-h - 15}Z`, '#fff3c4')));
export const frame = (x, y, w, h, art = '', color = '#b57b52', back = '#fdf3e3') => g(rect(x - w / 2 - 6, y - h / 2 - 6, w + 12, h + 12, color, 3), clip(rect(x - w / 2, y - h / 2, w, h, '#fff'), rect(x - w / 2, y - h / 2, w, h, back), move(x, y, art)));

// ── 화면이 있는 물건 ────────────────────────────────────
/** 휴대폰. art는 가운데가 (0, 0)인 84×150 화면 안에 그린다. */
export const phone = (x, y, s = 1, r = 0, art = '', { screen = '#fff7ef', shell = '#3b3350' } = {}) => place(x, y, s, r, rect(-48, -84, 96, 168, shell, 14), clip(rect(-42, -75, 84, 150, '#fff', 7), rect(-42, -75, 84, 150, screen), art), rect(-12, -81, 24, 3.6, dark(shell, 0.4), 1.8));
export const phoneBack = (s = 1, r = 0, shell = '#3b3350') => place(0, 0, s, r, rect(-13, -25, 26, 48, shell, 6), rect(-9, -21, 9, 12, light(shell, 0.2), 3), circle(-4.6, -17.6, 2.2, '#1d1830'));
export const phoneSide = (s = 1, r = 0, glowing = 0) => place(0, 0, s, r, glowing ? halo(0, 0, 60, '#bfe0ff', glowing) : '', rect(-13, -24, 26, 48, '#3b3350', 6), rect(-10.4, -20, 20.8, 40, '#dff0ff', 3), line('M-6,-12 h9 M-6,-5 h12 M-2,3 h9', '#9fb9d8', 2.6));
export const chat = (list, { mine = '#ffd97a', other = '#ffffff', x = -36, w = 72, y = -58 } = {}) => { let at = y; return list.map(([who, width, rows = 1, art]) => { const bw = w * width; const bh = 8 + rows * 9; const bx = who ? x + w - bw : x; const out = g(rect(bx, at, bw, bh, who ? mine : other, 7), art ? move(bx + bw / 2, at + bh / 2, art) : [...Array(rows)].map((_, i) => line(`M${bx + 7},${at + 8.6 + i * 9} h${(bw - 14) * (i === rows - 1 && rows > 1 ? 0.6 : 1)}`, who ? '#c79a35' : '#c3b3c4', 2.6))); at += bh + 7; return out; }); };
/** 노트북과 모니터. art는 왼쪽 위가 (0, 0)인 200×120 화면에 그린다. */
export const laptop = (x, y, s = 1, art = '', screen = '#f6fbff') => place(x, y, s, 0, rect(-108, -136, 216, 134, '#5d5872', 9), move(-100, -128, clip(rect(0, 0, 200, 120, '#fff', 3), rect(0, 0, 200, 120, screen), art)), path('M-128,-4 H128 L138,8 Q138,12 132,12 H-132 Q-138,12 -138,8Z', '#a9a4bd'), rect(-26, -2, 52, 5, '#8c87a3', 2));
export const laptopBack = (x, y, s = 1, color = '#8d88a6') => place(x, y, s, 0, rect(-108, -136, 216, 136, color, 10), rect(-108, -136, 216, 8, light(color, 0.2), 4), heart(0, -64, 1, light(color, 0.35)), rect(-124, -4, 248, 10, dark(color, 0.2), 4));
export const monitor = (x, y, s = 1, art = '', screen = '#f6fbff') => place(x, y, s, 0, rect(-10, -26, 20, 24, '#6b667f'), oval(0, -1, 40, 6, '#5a556d'), rect(-110, -156, 220, 136, '#45405a', 9), move(-100, -148, clip(rect(0, 0, 200, 120, '#fff', 3), rect(0, 0, 200, 120, screen), art)));
export const monitorBack = (x, y, s = 1, color = '#6b667f') => place(x, y, s, 0, rect(-10, -26, 20, 24, dark(color, 0.2)), oval(0, -1, 40, 6, dark(color, 0.24)), rect(-110, -156, 220, 136, color, 10), rect(-34, -112, 68, 48, light(color, 0.1), 6));
export const codeLines = (n = 9, seed = 3) => spread(n, seed).map(([a, b], i) => g(rect(10, 10 + i * 12, 8, 4, '#c3b9d6', 2), rect(26 + (i % 3) * 12, 10 + i * 12, 30 + a * 40, 4.6, ['#7f9cc4', '#e58a9b', '#8fae9f'][i % 3], 2), rect(62 + a * 40 + (i % 3) * 12, 10 + i * 12, 20 + b * 46, 4.6, '#b9aecb', 2)));

export { bob, glim, halo, spread };
