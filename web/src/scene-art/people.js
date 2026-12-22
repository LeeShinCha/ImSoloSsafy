// 그림 속 사람. 머리 가운데가 (0, 0)이고 머리 반지름이 약 50이다. 어깨 y 92, 허리 y 186, 발 y 455.
import { blink, bob, circle, dark, el, g, light, line, mix, oval, path, place, sway } from './kit.js';

export const SKIN = { fair: '#ffe4d4', warm: '#fcd6bd', tan: '#efbf9d' };
const INK = '#44283c';

// ── 얼굴 ───────────────────────────────────────────────
function eye(kind, side, { look, iris, lash, thin }) {
  const [lx, ly] = look;
  const wing = lash ? line(`M${8.6 * side},-5.5 l${4.4 * side},-3.4`, INK, 2.6) : '';
  const lid = (y, w = 3.1) => line(`M-8.8,${y} Q0,${y - 7.6} 8.8,${y}`, INK, w);
  const ball = (ry, open = 1) =>
    g(
      oval(0, 0.6, 8.6, ry + 0.8, '#fffdf8'),
      oval(lx, ly + 0.8, 5.9, ry * 0.94, iris),
      oval(lx, ly + 2.6, 4.2, ry * 0.52, light(iris, 0.28)),
      oval(lx, ly + 0.6, 2.7, ry * 0.5, '#2b1526'),
      circle(lx - 2, ly - 2.6 * open, 2.1, '#ffffff'),
      circle(lx + 2.2, ly + 3, 1, '#ffffff', { opacity: 0.85 }),
    );
  const art = {
    open: () => [ball(8), lid(-3.4), wing],
    soft: () => [ball(6.6, 0.6), lid(-2.2, 3.4), wing],
    wide: () => [ball(9.6), lid(-5.4), wing],
    happy: () => [line('M-8.6,3 Q0,-8.4 8.6,3', INK, 3.5), lash ? line(`M${8.4 * side},1.4 l${4 * side},-2.6`, INK, 2.4) : ''],
    closed: () => [line('M-8.6,-1 Q0,5.8 8.6,-1', INK, 3.3), lash ? line(`M${7.4 * side},1.6 l${3.6 * side},2.4`, INK, 2.2) : ''],
    sleepy: () => [ball(5.2, 0.3), line('M-9,-3 L9,-2.4', INK, 3.6)],
    tight: () => [line(`M${-7 * side},-5 L${5 * side},0 L${-7 * side},5`, INK, 3.3)],
  }[kind]();
  return el('g', { transform: thin === 1 ? undefined : `scale(${thin} 1)` }, art);
}

const BROW = {
  flat: 'M-9.5,1.5 Q0,-4 9.5,-0.5',
  up: 'M-9.5,-1.5 Q0,-8.4 9.5,-3.6',
  worry: 'M-9.5,3 Q1,-1 9.5,-6',
  angry: 'M-9.5,-4 Q0,-3 9.5,3.4',
};
const MOUTH = {
  smile: () => line('M-10,-1.5 Q0,8.6 10,-1.5', '#a94452', 3),
  small: () => line('M-5.6,0 Q0,4.4 5.6,0', '#a94452', 2.9),
  grin: () => g(path('M-12,-4 Q0,-0.6 12,-4 Q10.6,11.6 0,11.6 Q-10.6,11.6 -12,-4Z', '#8b2c3d'), path('M-6.6,8.6 Q0,3.4 6.6,8.6 Q3.4,11.4 0,11.5 Q-3.4,11.4 -6.6,8.6Z', '#f2858a'), path('M-10.6,-3.4 Q0,-0.4 10.6,-3.4 L9.8,0 Q0,2.2 -9.8,0Z', '#fffdf8')),
  talk: () => g(path('M-7.4,-2.6 Q0,-4.6 7.4,-2.6 Q6.6,8.4 0,8.4 Q-6.6,8.4 -7.4,-2.6Z', '#8b2c3d'), path('M-4,6 Q0,2.8 4,6 Q2,8.2 0,8.3 Q-2,8.2 -4,6Z', '#f2858a')),
  oh: () => oval(0, 2, 4.4, 5.6, '#8b2c3d'),
  flat: () => line('M-6.6,1 L6.6,0.4', '#a94452', 2.9),
  sad: () => line('M-8,4 Q0,-4 8,4', '#a94452', 3),
  wavy: () => line('M-9.6,2 q4.8,-6 9.6,0 t9.6,0', '#a94452', 2.9),
  pout: () => line('M-5,3.4 Q0,-1.6 5,3.4', '#a94452', 3),
  cat: () => line('M-8.4,-1 Q-4.2,5 0,0 Q4.2,5 8.4,-1', '#a94452', 2.8),
};

function faceArt({ turn = 0, tip = 0, eyes = 'open', brows = 'flat', mouth = 'smile', blush = 0.45, look = [turn * 2.4, 0], iris = '#5b3a35', lash, skin, tear, sweat, beat = 0 }) {
  const x = turn * 12;
  const shade = mix(skin, '#c8604f', 0.34);
  const [leftKind, rightKind] = Array.isArray(eyes) ? eyes : [eyes, eyes];
  const thinL = turn < 0 ? 1 + turn * 0.24 : 1;
  const thinR = turn > 0 ? 1 - turn * 0.24 : 1;
  const L = [x - 19.5 + turn * 1.5, 1 + tip];
  const R = [x + 19.5 + turn * 1.5, 1 + tip];
  const pair = (kind, at, side, thin) => place(at[0], at[1], 1, 0, blink(4.6, 0, 0, beat, eye(kind, side, { look, iris, lash, thin })));
  return g(
    blush ? [oval(L[0] - 4, 19 + tip, 10.5, 6.4, '#ff7f83', { opacity: blush }), oval(R[0] + 4, 19 + tip, 10.5, 6.4, '#ff7f83', { opacity: blush })] : '',
    pair(leftKind, L, -1, thinL),
    pair(rightKind, R, 1, thinR),
    place(L[0], L[1] - 17, 1, 0, line(BROW[brows], mix(INK, '#6b4436', 0.35), 3)),
    place(R[0], R[1] - 17, 1, 0, el('g', { transform: 'scale(-1 1)' }, line(BROW[brows], mix(INK, '#6b4436', 0.35), 3))),
    line(`M${x * 1.25 - 1},${13 + tip} q3.2,3.4 -0.6,4.6`, shade, 2.2),
    place(x * 1.12, 27.5 + tip, 1, 0, MOUTH[mouth]()),
    tear ? path(`M${L[0] - 2},${12 + tip} q-5.4,8.4 0,10.4 q5.4,-2 0,-10.4Z`, '#9fd8f2') : '',
    sweat ? path(`M${40},${-26} q-6,9.6 0,11.8 q6,-2.2 0,-11.8Z`, '#a9def5') : '',
  );
}

// ── 머리 모양: back은 몸 뒤, front는 얼굴 위 ─────────────
const FRINGE = {
  see: 'M-51,16 C-60,-42 -38,-69 0,-69 C38,-69 60,-42 51,16 C50,0 48,-12 43,-24 C37,-16 28,-13 21,-17 C15,-10 1,-9 -5,-16 C-13,-10 -30,-11 -40,-23 C-47,-10 -50,2 -51,16Z',
  side: 'M-51,20 C-60,-42 -36,-69 2,-69 C40,-69 60,-40 51,20 C50,-4 44,-26 20,-46 C8,-26 -22,-16 -42,-20 C-48,-8 -50,4 -51,20Z',
  part: 'M-51,12 C-59,-42 -38,-69 0,-69 C38,-69 59,-42 51,12 C50,-6 46,-20 38,-26 C22,-28 8,-38 1,-52 C-6,-38 -22,-28 -38,-26 C-46,-20 -50,-6 -51,12Z',
  comma: 'M-51,2 C-58,-44 -38,-69 2,-69 C40,-69 58,-44 51,2 C49,-12 45,-24 37,-32 C31,-20 14,-15 -1,-33 C-4,-18 -20,-9 -37,-17 C-44,-16 -48,-8 -51,2Z',
  up: 'M-51,2 C-59,-46 -36,-72 4,-72 C42,-72 59,-46 51,2 C49,-14 46,-26 40,-34 C24,-48 -12,-50 -36,-36 C-44,-28 -49,-14 -51,2Z',
  neat: 'M-51,4 C-59,-44 -38,-68 0,-68 C38,-68 59,-44 51,4 C49,-10 47,-22 42,-31 C30,-25 -14,-24 -34,-41 C-42,-28 -49,-12 -51,4Z',
};
const curls = (list, color) => list.map(([x, y, r]) => circle(x, y, r, color));

const HAIR = {
  long: c => ({
    back: path('M-54,-4 C-62,-52 -40,-73 0,-73 C40,-73 62,-52 54,-4 C55,40 66,96 60,146 C40,158 -40,158 -60,146 C-66,96 -55,40 -54,-4Z', dark(c, 0.16)),
    front: [path(FRINGE.see, c), path('M-51,10 C-55,40 -58,78 -56,112 C-48,112 -44,78 -45,40Z', c), path('M51,10 C55,40 58,78 56,112 C48,112 44,78 45,40Z', c)],
  }),
  wave: c => ({
    back: path('M-55,-6 C-62,-54 -40,-74 0,-74 C40,-74 62,-54 55,-6 C70,16 52,40 68,64 C78,88 58,104 66,130 C44,150 -44,150 -66,130 C-58,104 -78,88 -68,64 C-52,40 -70,16 -55,-6Z', dark(c, 0.16)),
    front: [path(FRINGE.side, c), path('M-51,14 C-66,34 -48,54 -64,78 C-68,96 -54,104 -58,118 C-44,108 -42,84 -46,66 C-42,48 -44,30 -45,20Z', c), path('M51,14 C66,34 48,54 64,78 C68,96 54,104 58,118 C44,108 42,84 46,66 C42,48 44,30 45,20Z', c)],
  }),
  bob: c => ({
    back: path('M-55,-4 C-62,-52 -40,-73 0,-73 C40,-73 62,-52 55,-4 C60,24 62,48 52,64 C30,72 -30,72 -52,64 C-62,48 -60,24 -55,-4Z', dark(c, 0.16)),
    front: [path(FRINGE.see, c), path('M-51,8 C-60,30 -60,54 -48,66 C-40,58 -40,30 -44,10Z', c), path('M51,8 C60,30 60,54 48,66 C40,58 40,30 44,10Z', c)],
  }),
  pony: c => ({
    back: [path('M34,-52 C78,-62 92,-14 84,34 C80,62 70,74 60,82 C62,50 58,10 30,-28Z', dark(c, 0.16)), path('M-53,2 C-60,-50 -40,-73 0,-73 C40,-73 60,-50 53,2Z', dark(c, 0.16))],
    front: [path(FRINGE.see, c), path('M-51,8 C-55,24 -54,40 -50,50 C-45,38 -45,20 -46,6Z', c), path('M51,8 C55,24 54,40 50,50 C45,38 45,20 46,6Z', c), oval(37, -50, 8, 10, '#e86f86')],
  }),
  bun: c => ({
    back: [circle(8, -80, 24, dark(c, 0.1)), line('M-6,-88 q14,-12 26,2', light(c, 0.12), 3), path('M-53,2 C-60,-50 -40,-73 0,-73 C40,-73 60,-50 53,2Z', dark(c, 0.16))],
    front: [path(FRINGE.side, c), path('M-51,8 C-55,26 -53,42 -48,50 C-44,36 -45,18 -46,6Z', c)],
  }),
  low: c => ({
    back: [oval(0, 52, 34, 22, dark(c, 0.2)), path('M-54,8 C-61,-52 -40,-73 0,-73 C40,-73 61,-52 54,8Z', dark(c, 0.16))],
    front: [path(FRINGE.part, c)],
  }),
  comma: c => ({ back: path('M-52,12 C-61,-48 -40,-72 0,-72 C40,-72 61,-48 52,12 C48,22 -48,22 -52,12Z', dark(c, 0.16)), front: path(FRINGE.comma, c) }),
  part: c => ({ back: path('M-53,20 C-62,-50 -40,-73 0,-73 C40,-73 62,-50 53,20 C48,34 -48,34 -53,20Z', dark(c, 0.16)), front: path(FRINGE.part, c) }),
  up: c => ({ back: path('M-52,8 C-61,-50 -38,-74 4,-74 C42,-74 61,-50 52,8Z', dark(c, 0.16)), front: path(FRINGE.up, c) }),
  neat: c => ({ back: path('M-52,10 C-61,-48 -40,-71 0,-71 C40,-71 61,-48 52,10Z', dark(c, 0.16)), front: path(FRINGE.neat, c) }),
  perm: c => ({
    back: [curls([[-46, -18, 16], [-40, -44, 19], [-18, -60, 20], [8, -64, 20], [32, -54, 20], [46, -30, 18], [48, -8, 13], [-49, 2, 12]], dark(c, 0.14)), path('M-50,8 C-58,-46 -38,-68 0,-68 C38,-68 58,-46 50,8Z', dark(c, 0.14))],
    front: [curls([[-38, -30, 15], [-20, -34, 16], [0, -36, 15], [19, -34, 16], [37, -28, 14], [-27, -50, 18], [2, -56, 19], [28, -50, 17]], c), line('M-34,-34 q6,-10 14,-2 M-6,-42 q8,-9 15,1 M20,-38 q7,-8 14,2 M-14,-58 q10,-9 20,0', light(c, 0.2), 2.6)],
  }),
  tied: c => ({
    back: [path('M-18,34 C-30,80 -22,120 -6,150 C8,120 24,80 18,34Z', dark(c, 0.2)), path('M-53,14 C-61,-50 -40,-73 0,-73 C40,-73 61,-50 53,14Z', dark(c, 0.16))],
    front: [path(FRINGE.part, c), path('M-50,8 C-56,30 -54,52 -46,64 C-44,44 -45,24 -45,8Z', c)],
  }),
  gray: c => ({ back: path('M-52,14 C-60,-46 -40,-70 0,-70 C40,-70 60,-46 52,14Z', dark(c, 0.12)), front: path('M-51,8 C-58,-44 -38,-68 0,-68 C38,-68 58,-44 51,8 C48,-10 44,-24 34,-36 C14,-46 -20,-44 -36,-34 C-46,-22 -49,-8 -51,8Z', c) }),
};
const SHINE = 'M-34,-46 C-18,-60 14,-62 32,-50 C16,-55 -14,-54 -32,-41Z';

function headArt(p) {
  const { skin, hair, hairColor, turn = 0, tilt = 0, ear = true } = p;
  const shade = mix(skin, '#d8705c', 0.24);
  const shift = turn * 5;
  return {
    back: place(-shift * 0.6, 0, 1, 0, hair.back),
    front: g(
      ear ? [oval(-47 + shift, 6, 7.5, 11, shade), oval(47 + shift, 6, 7.5, 11, shade)] : '',
      path('M-47,-10 C-49,-60 49,-60 47,-10 C48,20 31,46 9,54 C3,56 -3,56 -9,54 C-31,46 -48,20 -47,-10Z', skin),
      path('M-46,-16 C-40,-6 40,-6 46,-16 C44,-52 -44,-52 -46,-16Z', shade, { opacity: 0.3 }),
      faceArt({ ...p, skin }),
      place(shift, 0, 1, 0, hair.front, path(SHINE, light(hairColor, 0.32), { opacity: 0.55 })),
      p.hat ?? '',
    ),
    tilt,
  };
}

// ── 몸 ─────────────────────────────────────────────────
const bodyPath = (w, waist, hip) =>
  `M-17,64 C-20,78 -${w * 0.66},76 -${w},92 C-${w + 5},104 -${w - 2},150 -${waist},188 L-${hip},262 L${hip},262 L${waist},188 C${w - 2},150 ${w + 5},104 ${w},92 C${w * 0.66},76 20,78 17,64Z`;

const OUTFIT = {
  knit: (c, d, w) => [path('M-19,68 Q0,88 19,68 L23,74 Q0,98 -23,74Z', dark(c, 0.14)), line(`M-${w - 16},252 Q0,258 ${w - 16},252`, dark(c, 0.14), 4), line('M-20,120 v110 M0,124 v112 M20,120 v110', dark(c, 0.08), 3, { opacity: 0.6 })],
  tee: c => [path('M-20,67 Q0,90 20,67 L24,72 Q0,100 -24,72Z', dark(c, 0.12))],
  shirt: (c, d) => [path('M-18,62 L0,86 L18,62 L27,74 L8,104 L0,90 L-8,104 L-27,74Z', light(c, 0.5)), line('M0,92 V258', dark(c, 0.16), 2.4), [116, 146, 176, 206, 236].map(y => circle(0, y, 2.6, dark(c, 0.36)))],
  hoodie: (c, d) => [path('M-30,70 C-22,100 22,100 30,70 C40,86 26,116 0,116 C-26,116 -40,86 -30,70Z', dark(c, 0.16)), line('M-9,108 v26 M9,108 v30', light(c, 0.7), 3.4), path('M-34,196 L34,196 L42,238 L-42,238Z', dark(c, 0.1))],
  cardigan: (c, d) => [path('M-20,66 L-14,262 L14,262 L20,66 Q0,86 -20,66Z', d), path('M-20,67 Q0,88 20,67 L22,72 Q0,96 -22,72Z', dark(d, 0.12)), line('M-19,72 C-22,130 -16,200 -15,262 M19,72 C22,130 16,200 15,262', dark(c, 0.2), 5)],
  suit: (c, d, w, tie = '#8f3f56') => [path('M-18,62 L0,146 L18,62Z', '#fffaf2'), tie ? path('M-6,78 L6,78 L4,90 L8,136 L0,148 L-8,136 L-4,90Z', tie) : '', path('M-19,60 L-34,78 L-22,112 L-30,118 L-2,176 L0,150Z', light(c, 0.14)), path('M19,60 L34,78 L22,112 L30,118 L2,176 L0,150Z', light(c, 0.14)), line('M0,160 V260', dark(c, 0.3), 2.6), circle(5, 190, 3.4, dark(c, 0.4)), circle(5, 216, 3.4, dark(c, 0.4))],
  dress: (c, d) => [path('M-22,66 Q0,104 22,66 L27,70 Q0,116 -27,70Z', light(c, 0.55)), path('M-46,180 Q0,192 46,180 L47,194 Q0,206 -47,194Z', dark(c, 0.2))],
  apron: (c, d) => [path('M-20,67 Q0,90 20,67 L24,72 Q0,100 -24,72Z', dark(c, 0.12)), path('M-28,112 Q0,120 28,112 L34,170 L54,262 L-54,262 L-34,170Z', d), line('M-28,112 L-18,72 M28,112 L18,72', d, 6), path('M-20,196 h40 v30 q-20,8 -40,0Z', dark(d, 0.1))],
  coat: (c, d) => [path('M-18,60 L0,104 L18,60 L42,76 L20,136 L0,112 L-20,136 L-42,76Z', dark(c, 0.12)), line('M0,114 V262', dark(c, 0.26), 2.6), [150, 184, 218].map(y => [circle(-10, y, 3.8, dark(c, 0.42)), circle(10, y, 3.8, dark(c, 0.42))])],
  work: (c, d) => [path('M-18,62 L0,88 L18,62 L28,76 L10,106 L0,92 L-10,106 L-28,76Z', light(c, 0.35)), line('M0,94 V260', dark(c, 0.3), 3), path('M16,126 h30 v24 h-30Z', dark(c, 0.14)), path('M20,130 h22 v7 h-22Z', d)],
  pajama: (c, d) => [path('M-18,62 L0,96 L18,62 L30,74 L12,112 L0,98 L-12,112 L-30,74Z', light(c, 0.5)), line('M0,98 V258', dark(c, 0.14), 2.4), [122, 158, 194, 230].map(y => circle(0, y, 3.4, d)), [[-34, 120], [-26, 168], [-36, 214], [30, 136], [36, 186], [26, 226]].map(([x, y]) => circle(x, y, 4, d, { opacity: 0.75 }))],
  gown: (c, d) => [path('M-48,86 Q-26,118 0,104 Q26,118 48,86 L56,96 Q28,134 0,120 Q-28,134 -56,96Z', d), path('M-34,130 L0,204 L34,130 Q0,150 -34,130Z', light(c, 0.24)), line('M-22,146 L22,162 M22,146 L-22,162 M-14,172 L14,184 M14,172 L-14,184', d, 2.6), path('M-42,184 Q0,214 42,184 L44,194 Q0,226 -44,194Z', d)],
  officer: (c, d, w) => [path('M-19,58 Q0,74 19,58 L21,76 Q0,92 -21,76Z', dark(c, 0.24)), line('M0,82 V262', d, 3), [108, 138, 168, 198].map(y => [line(`M-24,${y} H24`, d, 3.4), circle(-24, y, 4, d), circle(24, y, 4, d)]), path(`M-${w + 6},88 q6,-14 26,-14 l6,14 q-16,4 -26,16Z`, d), path(`M${w + 6},88 q-6,-14 -26,-14 l-6,14 q16,4 26,16Z`, d), path('M-46,184 H46 L47,198 H-47Z', dark(c, 0.3)), path('M-8,182 h16 v18 h-16Z', d)],
  robe: (c, d) => [path('M-19,60 L4,150 L-6,262 L20,262 L22,150 L19,60 L0,96Z', light(c, 0.3)), line('M-19,60 L6,150 M19,60 L-2,120', d, 7), path('M-46,176 H46 L47,192 H-47Z', d)],
};

const reach = ([sx, sy], [hx, hy], bend, l1 = 74, l2 = 72) => {
  const dx = hx - sx;
  const dy = hy - sy;
  const far = Math.hypot(dx, dy) || 1;
  const dist = Math.min(far, l1 + l2 - 1);
  const a = Math.acos(Math.max(-1, Math.min(1, (l1 * l1 + dist * dist - l2 * l2) / (2 * l1 * dist))));
  const base = Math.atan2(dy, dx) + a * bend;
  return [sx + Math.cos(base) * l1, sy + Math.sin(base) * l1];
};

function hand(kind, angle, skin, x, y) {
  const shade = mix(skin, '#d8705c', 0.3);
  const art = {
    rest: () => [oval(0, 9, 10.5, 14, skin), oval(-9, 5, 4.6, 9, skin, { transform: 'rotate(28 -9 5)' }), line('M-3,17 v5 M3,17.6 v5', shade, 1.8)],
    fist: () => [circle(0, 8, 12.4, skin), line('M-7,12 q3,3 5,0 q3,3 5,0 q3,3 5,0', shade, 1.9), oval(-9, 5, 5, 8, skin, { transform: 'rotate(34 -9 5)' })],
    open: () => [oval(0, 9, 11.4, 12, skin), [-8, -2.8, 2.8, 8].map((fx, i) => el('rect', { x: fx - 2.9, y: 11, width: 5.8, height: [14, 18, 18, 14][i], rx: 2.9, fill: skin, transform: `rotate(${-fx * 1.7} ${fx} 12)` })), el('rect', { x: -17, y: 2, width: 6, height: 15, rx: 3, fill: skin, transform: 'rotate(42 -14 4)' }), line('M-2.8,14 v6 M2.8,14 v6', shade, 1.4)],
    point: () => [circle(0, 8, 11, skin), el('rect', { x: -3, y: 10, width: 6.6, height: 21, rx: 3.3, fill: skin }), oval(-8, 7, 4.6, 7.4, skin)],
    none: () => [],
  }[kind]();
  return place(x, y, 1, angle, art);
}

function arm(p, side) {
  const set = p[side < 0 ? 'left' : 'right'] ?? {};
  const w = p.w - 7;
  const shoulder = [side * w, 104];
  const to = set.to ?? [side * (w + 14), 247];
  const bend = (set.bend ?? 1) * (side < 0 ? 1 : -1);
  const elbow = set.elbow ?? reach(shoulder, to, bend);
  const [ex, ey] = elbow;
  const far = Math.hypot(to[0] - ex, to[1] - ey) || 1;
  const k = Math.min(1, 72 / far);
  const end = [ex + (to[0] - ex) * k, ey + (to[1] - ey) * k];
  const angle = (Math.atan2(end[1] - ey, end[0] - ex) * 180) / Math.PI - 90;
  const cloth = p.sleeve ?? p.color;
  const tone = side < 0 ? dark(cloth, 0.03) : dark(cloth, 0.1);
  const thick = p.thick ?? 31;
  const cut = p.short ? 0.02 : 0.9;
  const wrist = [ex + (end[0] - ex) * cut, ey + (end[1] - ey) * cut];
  const fore = g(
    line(`M${ex},${ey} L${end[0]},${end[1]}`, p.skin, 17),
    p.short ? line(`M${ex},${ey} L${end[0]},${end[1]}`, p.skin, 19) : line(`M${ex},${ey} L${wrist[0]},${wrist[1]}`, tone, thick * 0.86),
    p.short ? '' : line(`M${ex + (end[0] - ex) * 0.86},${ey + (end[1] - ey) * 0.86} L${wrist[0]},${wrist[1]}`, p.cuff ?? dark(cloth, 0.26), thick * 0.88),
    set.hold ? place(end[0], end[1], 1, 0, set.hold) : '',
    hand(set.hand ?? 'rest', angle + (set.twist ?? 0), p.skin, end[0], end[1]),
    set.over ? place(end[0], end[1], 1, 0, set.over) : '',
  );
  const upper = p.short
    ? [line(`M${shoulder[0]},${shoulder[1]} L${ex},${ey}`, p.skin, 20), line(`M${shoulder[0]},${shoulder[1]} L${shoulder[0] + (ex - shoulder[0]) * 0.52},${shoulder[1] + (ey - shoulder[1]) * 0.52}`, tone, thick + 5, { 'stroke-linecap': 'butt' }), circle(shoulder[0], shoulder[1], (thick + 3) / 2, tone)]
    : line(`M${shoulder[0]},${shoulder[1]} L${ex},${ey}`, tone, thick);
  return g(set.wave ? sway(set.wave, 0.7, ex, ey, 0, fore) : '', upper, set.wave ? '' : fore);
}

function legs(p) {
  if (!p.legs) return '';
  const { left = [-22, 446], right = [22, 446], color = '#5c5570', shoe = '#4a3442', skirt, bare, knees = [1, -1] } = p.legs;
  const one = (hip, foot, bend, side) => {
    const knee = reach([hip, 256], foot, bend, 97.3, 97.3);
    const d = `M${hip},252 L${knee[0]},${knee[1]} L${foot[0]},${foot[1]}`;
    return g(
      bare ? line(d, p.skin, 24) : line(d, side < 0 ? color : dark(color, 0.1), 33),
      path(`M${foot[0] - 14},${foot[1] - 6} h28 q${side * 3},3 ${side < 0 ? 0 : 6},14 q-2,6 -10,6 h-${side < 0 ? 26 : 24} q-10,0 -8,-8 q2,-8 8,-12Z`, shoe),
    );
  };
  return g(one(-19, left, knees[0], -1), one(19, right, knees[1], 1), skirt ? path(`M-${p.hip - 1},236 C-${p.hip + 14},290 -${p.hip + 24},330 -${p.hip + 22},${skirt} Q0,${skirt + 16} ${p.hip + 22},${skirt} C${p.hip + 24},330 ${p.hip + 14},290 ${p.hip - 1},236Z`, p.legs.skirtColor ?? p.color) : '');
}

/**
 * 사람 한 명. at은 머리 가운데 자리, s는 크기다.
 * left/right는 화면에서 본 팔이다: { to:[x,y] 손 자리, bend:-1이면 팔꿈치가 반대로, hand, hold/over: 손에 든 것 }
 */
export function person({ at: [x, y], s = 1, tilt = 0, lean = 0, flipped, still, beat = 0, shadow = true, ...rest }) {
  const base = { skin: SKIN.fair, hairStyle: 'comma', hairColor: '#4d3038', wear: 'knit', color: '#7f9cc4', color2: '#fff3df', woman: false, beat, ...rest };
  const w = base.w ?? (base.woman ? 49 : 58);
  const p = { ...base, w, waist: base.woman ? w - 11 : w - 7, hip: base.hip ?? (base.woman ? w - 1 : w - 5), lash: base.lash ?? base.woman, thick: base.thick ?? (base.woman ? 27 : 32) };
  p.hair = HAIR[p.hairStyle](p.hairColor);
  const neck = mix(p.skin, '#d8705c', 0.26);
  const breathe = (...c) => (still ? g(...c) : bob(0, 2.4, 2.1, beat, ...c));

  if (p.view === 'back') return backView({ ...p, x, y, s, lean, tilt, breathe });

  const head = headArt(p);
  const front = [p.left, p.right].map(set => !set?.behind);
  const whole = g(
    legs(p),
    breathe(
      place(0, 0, 1, tilt * 0.6, head.back),
      p.behind ?? '',
      front[0] ? '' : arm(p, -1),
      front[1] ? '' : arm(p, 1),
      path('M-15,36 V72 Q0,88 15,72 V36Z', p.skin),
      path('M-15,46 Q0,66 15,46 V58 Q0,76 -15,58Z', neck),
      path(bodyPath(w, p.waist, p.hip), p.color),
      path(`M${w},92 C${w + 5},104 ${w - 2},150 ${p.waist},188 L${p.hip},262 L${p.hip - 24},262 C${p.waist - 12},200 ${w - 10},150 ${w - 16},84Z`, dark(p.color, 0.18), { opacity: 0.55 }),
      OUTFIT[p.wear](p.color, p.color2, w, p.tie),
      p.chest ?? '',
      front[0] ? arm(p, -1) : '',
      front[1] ? arm(p, 1) : '',
      sway(still ? 0.01 : 1.1, 2.6, 0, 60, beat, el('g', { transform: tilt ? `rotate(${tilt} 0 50)` : undefined }, head.front)),
      p.above ?? '',
    ),
  );
  return el('g', { transform: `translate(${x} ${y})${lean ? ` rotate(${lean} 0 ${200 * s})` : ''} scale(${flipped ? -s : s} ${s})` }, whole);
}

function backView({ x, y, s, lean, tilt, breathe, ...p }) {
  const c = p.hairColor;
  const longHair = ['long', 'wave'].includes(p.hairStyle);
  return el('g', { transform: `translate(${x} ${y})${lean ? ` rotate(${lean} 0 ${200 * s})` : ''} scale(${s})` },
    legs(p),
    breathe(
      path('M-15,36 V76 H15 V36Z', mix(p.skin, '#d8705c', 0.26)),
      path(bodyPath(p.w, p.waist, p.hip), p.color),
      path(`M${p.w},92 C${p.w + 5},104 ${p.w - 2},150 ${p.waist},188 L${p.hip},262 L${p.hip - 24},262 C${p.waist - 12},200 ${p.w - 10},150 ${p.w - 16},84Z`, dark(p.color, 0.18), { opacity: 0.55 }),
      p.wear === 'apron' ? line('M-30,184 Q0,192 30,184 M0,188 q-16,-14 -20,0 q4,12 20,0 q16,-14 20,0 q-4,12 -20,0', p.color2, 5) : line(`M-24,72 Q0,84 24,72`, dark(p.color, 0.2), 6),
      arm(p, -1),
      arm(p, 1),
      el('g', { transform: tilt ? `rotate(${tilt} 0 50)` : undefined },
        oval(-48, 6, 7, 10, p.skin), oval(48, 6, 7, 10, p.skin),
        path(longHair ? 'M-54,-4 C-62,-52 -40,-73 0,-73 C40,-73 62,-52 54,-4 C56,40 60,90 56,132 C40,146 -40,146 -56,132 C-60,90 -56,40 -54,-4Z' : 'M-53,2 C-62,-50 -40,-73 0,-73 C40,-73 62,-50 53,2 C52,34 34,54 0,56 C-34,54 -52,34 -53,2Z', c),
        path(SHINE, light(c, 0.3), { opacity: 0.5 }),
        p.hairStyle === 'bun' ? circle(4, -76, 24, dark(c, 0.08)) : '',
        p.hairStyle === 'pony' ? [path('M-14,-34 C-34,20 -22,70 0,96 C22,70 34,20 14,-34Z', dark(c, 0.14)), oval(0, -32, 13, 8, '#e86f86')] : '',
        longHair ? line('M-26,-10 C-30,40 -30,90 -26,130 M0,-14 V136 M26,-10 C30,40 30,90 26,130', dark(c, 0.16), 3) : '',
        p.hat ?? '',
      ),
      p.above ?? '',
    ),
  );
}

/** 멀리 있는 사람의 실루엣 */
export function shape({ at: [x, y], s = 1, color = '#5d4663', woman = false, opacity = 1 }) {
  return el('g', { transform: `translate(${x} ${y}) scale(${s})`, opacity },
    circle(0, 0, 47, color),
    woman ? path('M-50,-6 C-56,-56 56,-56 50,-6 C52,30 56,60 50,84 L-50,84 C-56,60 -52,30 -50,-6Z', color) : '',
    path('M-14,40 V70 C-40,72 -62,82 -64,110 L-58,262 H58 L64,110 C62,82 40,72 14,70 V40Z', color));
}
