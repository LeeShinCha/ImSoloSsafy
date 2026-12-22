// 먹선 붓. 모든 그림은 여기 있는 고양이(자세·표정), 집사, 소품을 겹쳐서 만든다. 색은 고양이의 감색 하나뿐이다.
export const INK = '#171411';
export const CAT = '#f58a3c';
const PAPER = '#fffdf8';

let n = 0; // 그려지는 차례
const next = () => { n += 1; return n; };

/** 선 */
export const line = (d, w = 3, c = INK) => `<path class="l" pathLength="1" style="--i:${next()}" d="${d}" fill="none" stroke="${c}" stroke-width="${w}"/>`;
/** 채운 면 */
export const area = (d, c = PAPER, o = 1) => `<path class="f" style="--i:${next()}" d="${d}" fill="${c}"${o < 1 ? ` fill-opacity="${o}"` : ''}/>`;
/** 면을 칠하고 테두리를 두 번 겹쳐 그어 굵기가 흔들리는 붓선처럼 보이게 한다 */
export const shape = (d, c = PAPER, w = 3) => `${area(d, c)}${line(d, w)}<g transform="translate(.9 .7)">${line(d, w * 0.45)}</g>`;
export const at = (x, y, inside, { s = 1, r = 0, flip = false } = {}) => `<g transform="translate(${x} ${y})${r ? ` rotate(${r})` : ''} scale(${flip ? -s : s} ${s})">${inside}</g>`;
export const box = (x, y, w, h) => `M${x} ${y + 1}L${x + w} ${y - 1}L${x + w - 1} ${y + h}L${x + 1} ${y + h + 1}Z`;
export const oval = (x, y, a, b = a) => `M${x - a} ${y}C${x - a} ${y - b * 1.34} ${x + a} ${y - b * 1.34} ${x + a} ${y}C${x + a} ${y + b * 1.34} ${x - a} ${y + b * 1.34} ${x - a} ${y}Z`;
/** 빗금 명암 */
export const hatch = (x, y, w, h, gap = 8, wide = 1.4) => {
  let d = '';
  for (let i = -h; i < w; i += gap) d += `M${x + Math.max(i, 0)} ${y + Math.max(-i, 0)}L${x + Math.min(i + h, w)} ${y + Math.min(h, w - i)}`;
  return line(d, wide);
};
export const word = (x, y, text, size = 40, r = -8, c = INK) => `<text class="f" style="--i:${next()}" transform="translate(${x} ${y}) rotate(${r})" font-size="${size}" fill="${c}" stroke="${PAPER}" stroke-width="6" paint-order="stroke">${text}</text>`;
export const rays = (x, y, a, b, count = 12, w = 2.4, from = 0, turn = 360) => line(Array.from({ length: count }, (_, i) => {
  const q = ((from + (turn * i) / count) * Math.PI) / 180;
  return `M${(x + Math.cos(q) * a).toFixed(1)} ${(y + Math.sin(q) * a).toFixed(1)}L${(x + Math.cos(q) * b).toFixed(1)} ${(y + Math.sin(q) * b).toFixed(1)}`;
}).join(''), w);
/** 팔다리: 굵은 검은 선 위에 흰 선을 얹는다 */
export const limb = (d, w = 20, c = PAPER) => `<g class="f" style="--i:${next()}" fill="none"><path d="${d}" stroke="${INK}" stroke-width="${w}"/><path d="${d}" stroke="${c}" stroke-width="${w - 6}"/></g>`;

/* ── 고양이 ── */
const HEAD = {
  up: 'M-27 -6C-29 -20 -29 -32 -25 -43C-18 -40 -12 -34 -8 -28C-3 -30 3 -30 8 -28C12 -34 18 -40 25 -43C29 -32 29 -20 27 -6C37 13 21 26 0 26C-21 26 -37 13 -27 -6Z',
  flat: 'M-27 -6C-34 -12 -42 -16 -48 -17C-40 -27 -28 -28 -16 -25C-6 -30 6 -30 16 -25C28 -28 40 -27 48 -17C42 -16 34 -12 27 -6C37 13 21 26 0 26C-21 26 -37 13 -27 -6Z',
};
const dot = (x, y, a, b, c = INK) => area(oval(x, y, a, b), c);
const EYES = {
  open: () => dot(-12, 0, 4.5, 6) + dot(12, 0, 4.5, 6) + dot(-10.5, -2, 1.5, 2, '#fff') + dot(13.5, -2, 1.5, 2, '#fff'),
  wide: () => shape(oval(-12, -1, 9), '#fff', 2.4) + shape(oval(12, -1, 9), '#fff', 2.4) + dot(-11, 0, 5) + dot(11, 0, 5) + dot(-9, -2, 1.6, 1.6, '#fff') + dot(13, -2, 1.6, 1.6, '#fff'),
  smug: () => line('M-20 -3L-5 -2M5 -2L20 -3', 3) + dot(-11, 1, 3.6, 3.4) + dot(11, 1, 3.6, 3.4),
  side: () => shape(oval(-12, 0, 8, 7), '#fff', 2.2) + shape(oval(12, 0, 8, 7), '#fff', 2.2) + dot(-7, 0, 3.4, 5) + dot(17, 0, 3.4, 5),
  happy: () => line('M-19 2Q-12 -8 -5 2M5 2Q12 -8 19 2', 3.4),
  sleep: () => line('M-19 -1Q-12 6 -5 -1M5 -1Q12 6 19 -1', 3.2),
  angry: () => line('M-20 -9L-5 -3M20 -9L5 -3', 3.6) + dot(-11, 2, 4, 5) + dot(11, 2, 4, 5),
};
const MOUTH = {
  cat: () => line('M-8 11Q-4 17 0 11Q4 17 8 11', 2.6),
  open: () => shape('M-7 11Q0 9 7 11Q6 22 0 22Q-6 22 -7 11Z', INK, 2),
  o: () => shape(oval(0, 15, 4, 5), INK, 1.6),
  grin: () => shape('M-11 10Q0 14 11 10Q9 21 0 21Q-9 21 -11 10Z', '#fff', 2.4),
  grump: () => line('M-7 16Q0 9 7 16', 2.8),
};
const head = ({ eye = 'open', mouth = 'cat', ear = 'up', back = false, glasses = false }) => shape(HEAD[ear], CAT, 3.6)
  + (back ? line('M-8 -24L-7 -8M0 -26V-6M8 -24L7 -8', 4)
    : area('M-15 14C-15 5 15 5 15 14C15 24 -15 24 -15 14Z', PAPER) + line('M0 -28V-17M-8 -27L-6 -18M8 -27L6 -18', 3.4)
      + line('M-26 9L-45 5M-26 14L-44 18M26 9L45 5M26 14L44 18', 1.7) + EYES[eye]() + area('M-4 6L4 6L0 10.5Z', INK) + MOUTH[mouth]()
      + (glasses ? line(`${oval(-12, 0, 11)}${oval(12, 0, 11)}M-1 -2Q0 -4 1 -2`, 2.4) : ''));

const TAIL = 'M0 0C18 4 34 -6 30 -24C28 -36 40 -40 44 -32';
const tail = (x, y, o = {}) => at(x, y, limb(TAIL, 15, CAT), o);
const BODY = {
  sit: o => [tail(24, 78, o.tail), shape('M-19 16C-32 40 -38 66 -32 86L32 86C38 66 32 40 19 16Z', CAT, 3.6) + area('M-11 24C-15 42 -12 58 0 60C12 58 15 42 11 24Z', PAPER) + line('M-10 86V62M10 86V62M-31 46L-20 49M31 46L20 49M-33 58L-22 60M33 58L22 60', 3), 0, 0, 0],
  loaf: o => [tail(58, 40, o.tail), shape('M-46 46C-50 8 -16 4 10 6C44 4 70 14 66 46Z', CAT, 3.6) + line('M28 8L26 20M40 10L39 22M52 15L49 26', 3.4), -20, 2, 0],
  sprawl: o => [tail(100, 22, { r: 20, ...o.tail }), limb('M18 30L4 52M34 32L30 54M84 32L96 52M72 34L78 56', 14, CAT) + shape('M-8 6C20 -14 88 -14 106 10C112 32 88 40 56 38L-6 36Z', CAT, 3.6) + line('M44 -8L46 5M58 -9L60 5M72 -7L73 7', 3.4), -22, 14, -16],
  walk: o => [tail(80, 20, { r: -60, ...o.tail }), limb('M4 42L-4 74M20 44L26 74M62 44L54 74M76 40L86 72', 14, CAT) + shape('M-12 14C18 6 62 4 84 16C90 34 84 50 72 50L0 50C-14 44 -18 28 -12 14Z', CAT, 3.6) + line('M36 8L37 20M48 7L49 20M60 9L60 21', 3.4), -20, 0, 0],
  leap: o => [tail(92, 22, { r: 10, ...o.tail }), limb('M0 14L-34 -8M8 28L-26 26M82 26L112 48M76 34L98 62', 14, CAT) + shape('M-14 6C18 -10 66 -4 92 18C94 34 84 42 66 40C40 34 14 38 -8 32Z', CAT, 3.6) + line('M34 -3L33 9M46 0L45 12M58 4L56 16', 3.4), -18, 2, -8],
  curl: o => ['', shape('M-54 14C-54 -26 54 -30 58 12C60 44 -52 46 -54 14Z', CAT, 3.6) + line('M8 -20L6 -8M22 -18L19 -6M34 -12L30 -2', 3.4) + (o.noTail ? '' : limb('M50 24C30 48 -10 46 -20 34', 15, CAT)), -26, 8, -14],
  melt: () => ['', shape('M-26 14C-58 18 -72 38 -90 50C-102 66 -44 70 6 68C62 72 116 68 106 54C94 42 74 40 58 26C40 8 18 4 0 6Z', CAT, 3.6) + line('M30 20L28 32M46 28L42 40M62 38L58 48', 3.4), -16, 4, -4],
  back: o => [tail(16, 80, { r: 8, ...o.tail }), shape('M-19 16C-34 40 -40 66 -34 86L34 86C40 66 34 40 19 16Z', CAT, 3.6) + line('M0 26V40M-9 28L-8 40M9 28L8 40M0 50V62', 4), 0, 0, 0],
  none: () => ['', '', 0, 0, 0],
};
/** pose: sit loaf sprawl walk leap curl melt back none(얼굴만).  paw: [x, y] 를 주면 앞발을 그쪽으로 뻗는다 */
export function cat(x, y, o = {}) {
  const [behind, body, hx, hy, hr] = BODY[o.pose ?? 'sit'](o);
  const paw = o.paw ? limb(`M${hx + 10} ${hy + 34}Q${(hx + 10 + o.paw[0]) / 2} ${o.paw[1] + 14} ${o.paw[0]} ${o.paw[1]}`, 17, CAT) : '';
  return at(x, y, behind + body + at(hx, hy, head({ back: o.pose === 'back', ...o }), { r: hr + (o.turn ?? 0) }) + paw, o);
}

/* ── 집사: 까치집 머리, 줄무늬 옷 ── */
const FACE = {
  calm: () => dot(-10, 4, 2.6, 3.4) + dot(10, 4, 2.6, 3.4) + line('M-5 17Q0 19 5 17', 2.4),
  smile: () => dot(-10, 4, 2.6, 3.4) + dot(10, 4, 2.6, 3.4) + line('M-8 14Q0 23 8 14', 2.6) + line('M-20 11L-17 15M-16 11L-13 15M13 11L16 15M17 11L20 15', 1.5, CAT),
  laugh: () => line('M-15 5Q-10 -2 -5 5M5 5Q10 -2 15 5', 2.6) + shape('M-9 12Q0 15 9 12Q7 24 0 24Q-7 24 -9 12Z', INK, 2),
  sleep: () => line('M-16 4Q-10 9 -4 4M4 4Q10 9 16 4', 2.6) + line('M-3 17Q0 15 4 17', 2.4),
  sleepy: () => line('M-16 2H-4M4 2H16', 2.6) + dot(-10, 5, 2.4, 2) + dot(10, 5, 2.4, 2) + shape(oval(0, 18, 4, 4.5), INK, 1.6),
  oops: () => dot(-10, 4, 2.6, 3.4) + dot(10, 4, 2.6, 3.4) + line('M-16 -5L-6 -8M16 -5L6 -8', 2.2) + line('M-8 19Q-4 13 0 18Q4 22 8 16', 2.4),
  down: () => line('M-15 5Q-10 8 -5 5M5 5Q10 8 15 5', 2.6) + line('M-5 16Q0 20 6 16', 2.4),
  shock: () => shape(oval(-10, 3, 6), '#fff', 2) + shape(oval(10, 3, 6), '#fff', 2) + dot(-10, 3, 2, 2) + dot(10, 3, 2, 2) + shape(oval(0, 18, 4, 5), INK, 1.6),
};
/** x, y 는 얼굴 가운데. L, R 은 [팔꿈치x, 팔꿈치y, 손x, 손y]. low 몸통 아래 끝 */
export function man(x, y, o = {}) {
  const low = o.low ?? 120;
  const arm = (side, a) => (a ? limb(`M${side * 36} 58L${a[0]} ${a[1]}L${a[2]} ${a[3]}`, 21) + shape(oval(a[2], a[3], 9), PAPER, 2.8) : '');
  const body = o.bare ? '' : shape(`M-15 30C-40 36 -48 52 -52 ${low}L52 ${low}C48 52 40 36 15 30Q0 42 -15 30Z`, PAPER, 3.4)
    + line(Array.from({ length: Math.max(0, Math.floor((low - 56) / 14)) }, (_, i) => `M${-44 - i} ${60 + i * 14}Q0 ${66 + i * 14} ${44 + i} ${60 + i * 14}`).join('') || 'M0 0', 2);
  const hair = 'M-31 6C-40 -34 -18 -46 -2 -43C2 -50 10 -50 12 -43C34 -42 38 -18 30 6C27 -4 25 -11 21 -16C11 -9 -3 -10 -10 -18C-14 -9 -25 -7 -31 6Z';
  const top = o.back ? shape('M-29 6C-40 -38 38 -52 30 6C28 34 -26 34 -29 6Z', INK, 3)
    : shape('M-27 -8C-29 18 -15 32 0 32C15 32 29 18 27 -8C25 -32 -25 -32 -27 -8Z', PAPER, 3.2) + shape(hair, INK, 2) + FACE[o.face ?? 'calm']();
  return at(x, y, body + (o.over ?? '') + at(0, 0, top, { r: o.tilt ?? 0 }) + arm(-1, o.L) + arm(1, o.R), o);
}

/* ── 소품 ── */
export const floor = (y, w = 400) => line(`M0 ${y}C${w * 0.3} ${y - 2} ${w * 0.7} ${y + 2} ${w} ${y}`, 2.6);
export const win = (x, y, w, h, inside = '') => shape(box(x, y, w, h), '#fff', 4) + inside + line(`M${x + w / 2} ${y}V${y + h}M${x} ${y + h / 2}H${x + w}`, 2.6);
export const door = (x, y, w, h, open = 0) => shape(box(x, y, w, h), open ? INK : PAPER, 4) + (open ? shape(`M${x} ${y}L${x + w - open} ${y + 10}V${y + h + 10}L${x} ${y + h}Z`, PAPER, 3.4) + shape(oval(x + w - open - 9, y + h / 2 + 8, 4), INK, 2) : shape(oval(x + w - 12, y + h / 2, 4), INK, 2));
export const laptop = (x, y, s = 1) => at(x, y, shape('M-46 -56L46 -56L46 0L-46 0Z', PAPER, 3) + shape(oval(0, -28, 6), INK, 2) + shape('M-56 0H56L62 10H-62Z', PAPER, 3), { s });
export const carton = (x, y, w, h, lid = '') => shape(box(x, y, w, h), PAPER, 3.8) + hatch(x + w * 0.72, y + 4, w * 0.24, h - 8, 7, 1.2) + (lid === 'tape' ? shape(box(x + w / 2 - 9, y - 1, 18, h * 0.5), '#fff', 2.4) : lid === 'open' ? shape(`M${x} ${y}L${x - 26} ${y + 20}L${x + 8} ${y + 26}L${x + 22} ${y}Z`, PAPER, 3) + shape(`M${x + w} ${y}L${x + w + 26} ${y + 20}L${x + w - 8} ${y + 26}L${x + w - 22} ${y}Z`, PAPER, 3) : '');
export const cushion = (x, y, w, h = 26) => shape(`M${x} ${y}Q${x + w / 2} ${y - 12} ${x + w} ${y}Q${x + w + 12} ${y + h / 2} ${x + w} ${y + h}Q${x + w / 2} ${y + h + 9} ${x} ${y + h}Q${x - 12} ${y + h / 2} ${x} ${y}Z`, PAPER, 3.2) + line(`M${x + 12} ${y + h - 5}Q${x + w / 2} ${y + h + 1} ${x + w - 12} ${y + h - 5}`, 1.6);
export const sofa = (x, y, w, h) => shape(`M${x + 14} ${y}Q${x + w / 2} ${y - 12} ${x + w - 14} ${y}V${y + h * 0.6}H${x + 14}Z`, PAPER, 3.6) + shape(`M${x} ${y + h * 0.3}Q${x + 14} ${y + h * 0.2} ${x + 28} ${y + h * 0.32}V${y + h * 0.56}H${x + w - 28}V${y + h * 0.32}Q${x + w - 14} ${y + h * 0.2} ${x + w} ${y + h * 0.3}V${y + h}H${x}Z`, PAPER, 3.6) + line(`M${x + w / 2} ${y + 4}V${y + h * 0.55}`, 2);
export const bowl = (x, y, s = 1, water = true) => at(x, y, shape('M-24 0H24L17 17H-17Z', PAPER, 3) + (water ? line('M-15 -4Q-7 -9 0 -4Q7 1 15 -4', 2) : dot(-8, -4, 5, 4) + dot(3, -6, 5, 4) + dot(12, -3, 5, 4)), { s });
export const wand = (x1, y1, x2, y2, x3, y3) => line(`M${x1} ${y1}L${x2} ${y2}`, 4.4) + line(`M${x2} ${y2}Q${(x2 + x3) / 2 + 14} ${(y2 + y3) / 2 - 22} ${x3} ${y3}`, 1.8) + at(x3, y3, shape('M0 0C-16 4 -18 20 -4 30C-2 20 0 14 0 0Z', PAPER, 2.4) + shape('M0 0C14 2 20 16 10 30C4 22 2 12 0 0Z', INK, 2.4));
export const lamp = (x, y, on = true) => line(`M${x} ${y}V${y + 130}M${x - 24} ${y + 131}H${x + 24}`, 4) + shape(`M${x - 18} ${y - 34}H${x + 18}L${x + 32} ${y}H${x - 32}Z`, PAPER, 3.4) + (on ? rays(x, y + 2, 26, 46, 5, 2, 30, 150) : '');
export const bird = (x, y, s = 1) => at(x, y, shape('M-14 2C-14 -14 10 -16 14 -2L24 0L14 5C10 16 -8 16 -14 2Z', '#fff', 2.8) + shape('M-6 2Q4 -6 6 6Q-2 10 -6 2Z', INK, 2) + dot(8, -3, 1.8, 1.8) + line('M-14 2L-26 -4M-2 12V20M4 12V20', 2.4), { s });
export const branch = (x, y, w) => line(`M${x} ${y}Q${x + w / 2} ${y - 16} ${x + w} ${y + 4}M${x + w * 0.3} ${y - 8}L${x + w * 0.38} ${y - 28}M${x + w * 0.62} ${y - 8}L${x + w * 0.72} ${y - 24}`, 4) + [0.12, 0.38, 0.72, 0.9].map(k => dot(x + w * k, y - 20 - (k * 30) % 9, 5, 5)).join('');
export const speed = (x, y, w, rows = 5, gap = 16) => line(Array.from({ length: rows }, (_, i) => `M${x + ((i * 37) % 30)} ${y + i * gap}H${x + w - ((i * 23) % 40)}`).join(''), 2.4);
export const spark = (x, y, s = 1) => at(x, y, line('M0 -14V-5M0 5V14M-14 0H-5M5 0H14', 3), { s });
export const sweat = (x, y) => shape(`M${x} ${y}C${x - 9} ${y + 13} ${x + 9} ${y + 13} ${x} ${y}Z`, '#fff', 2.2);
export const mark = (x, y, s = 1) => at(x, y, dot(0, 4, 9, 7, CAT) + dot(-10, -6, 3.6, 4.6, CAT) + dot(-3.6, -11, 3.6, 4.8, CAT) + dot(3.8, -11, 3.6, 4.8, CAT) + dot(10, -6, 3.6, 4.6, CAT), { s });

/** 그림 한 칸. 모서리를 조금씩 비틀어 손으로 그은 칸처럼 보이게 한다. edge 가 false 면 테두리 없는 칸 */
export function panel(draw, { w = 400, h = 300, alt = '', edge = true, id = '' }) {
  n = 0;
  const j = [...id].reduce((a, c) => a + c.charCodeAt(0), 0);
  const c = `M${3 + (j % 4)} ${3 + (j % 3)}L${w - 3 - (j % 5)} ${4 + (j % 4)}L${w - 4} ${h - 3 - (j % 4)}L${4 + (j % 3)} ${h - 4}Z`;
  const inside = draw();
  const frame = edge ? line(c, 5) + `<g transform="translate(1.4 1)">${line(c, 1.8)}</g>` : '';
  return `<svg class="cb-art" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${w} ${h}" role="img" aria-label="${alt}" style="--n:${n}" stroke-linecap="round" stroke-linejoin="round"><clipPath id="cb-${id}"><path d="${c}"/></clipPath><g clip-path="url(#cb-${id})">${edge ? `<path d="${c}" fill="${PAPER}"/>` : ''}${inside}</g>${frame}</svg>`;
}
