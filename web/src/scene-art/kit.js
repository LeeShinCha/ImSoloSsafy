// 상황 그림의 바탕 도구. 그림은 모두 코드로 직접 그린 SVG이고, 움직이는 부분은 SVG 안의 CSS로 움직인다.
// 한 장은 800×450이다. 화면 비율에 따라 위아래가 조금 잘려서 중요한 것은 y 60~390 안에 둔다.
export const W = 800;
export const H = 450;

// null: 움직이는 그림, 'still': 멈춘 그림, 숫자: 그 시각(초)의 한 장면(확인용)
let clock = null;
let defs = [];
let kinds = new Set();
let serial = 0;

const num = v => (typeof v === 'number' ? Math.round(v * 10) / 10 : v);
export const clean = text => text.replace(/-?\d+\.\d{2,}/g, v => String(Math.round(Number(v) * 10) / 10));

export function el(tag, attrs = {}, ...children) {
  let out = `<${tag}`;
  for (const key in attrs) if (attrs[key] !== undefined && attrs[key] !== false) out += ` ${key}="${num(attrs[key])}"`;
  const body = children.flat(9).filter(Boolean).join('');
  return body ? `${out}>${body}</${tag}>` : `${out}/>`;
}
export const g = (attrs, ...children) => (typeof attrs === 'string' || Array.isArray(attrs) ? el('g', {}, attrs, ...children) : el('g', attrs, ...children));
export const path = (d, fill, rest = {}) => el('path', { d, fill, ...rest });
export const line = (d, stroke, width, rest = {}) =>
  el('path', { d, fill: 'none', stroke, 'stroke-width': width, 'stroke-linecap': 'round', 'stroke-linejoin': 'round', ...rest });
export const rect = (x, y, w, h, fill, r = 0, rest = {}) => el('rect', { x, y, width: w, height: h, fill, rx: r || undefined, ...rest });
export const circle = (cx, cy, r, fill, rest = {}) => el('circle', { cx, cy, r, fill, ...rest });
export const oval = (cx, cy, rx, ry, fill, rest = {}) => el('ellipse', { cx, cy, rx, ry, fill, ...rest });
export const move = (x, y, ...children) => el('g', { transform: `translate(${num(x)} ${num(y)})` }, ...children);
export const place = (x, y, s, r, ...children) =>
  el('g', { transform: `translate(${num(x)} ${num(y)})${r ? ` rotate(${num(r)})` : ''}${s === 1 ? '' : ` scale(${s})`}` }, ...children);
export const flip = (x, ...children) => el('g', { transform: `translate(${num(x * 2)} 0) scale(-1 1)` }, ...children);

/** 두 색을 섞는다. t가 1이면 뒤의 색이다. */
export function mix(a, b, t) {
  const read = hex => [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16));
  const [p, q] = [read(a), read(b)];
  return `#${p.map((v, i) => Math.round(v + (q[i] - v) * t).toString(16).padStart(2, '0')).join('')}`;
}
export const dark = (color, t = 0.22) => mix(color, '#3a1d3c', t);
export const light = (color, t = 0.3) => mix(color, '#fff6e6', t);

const define = markup => {
  const id = `d${(serial += 1)}`;
  defs.push(markup(id));
  return id;
};
/** 위에서 아래로(또는 각도대로) 번지는 색. [[위치, 색, 투명도?], …] */
export function fade(stops, x2 = 0, y2 = 1, x1 = 0, y1 = 0) {
  const id = define(key => el('linearGradient', { id: key, x1, y1, x2, y2 },
    stops.map(([offset, color, alpha]) => el('stop', { offset, 'stop-color': color, 'stop-opacity': alpha }))));
  return `url(#${id})`;
}
export function glow(stops, cx = 0.5, cy = 0.5, r = 0.5) {
  const id = define(key => el('radialGradient', { id: key, cx, cy, r },
    stops.map(([offset, color, alpha]) => el('stop', { offset, 'stop-color': color, 'stop-opacity': alpha }))));
  return `url(#${id})`;
}
export function clip(shape, ...children) {
  const id = define(key => el('clipPath', { id: key }, shape));
  return el('g', { 'clip-path': `url(#${id})` }, ...children);
}
/** 동그란 빛 번짐 */
export const halo = (x, y, r, color, alpha = 0.6) => circle(x, y, r, glow([[0, color, alpha], [0.45, color, alpha * 0.4], [1, color, 0]]));

// ── 움직임 ─────────────────────────────────────────────
const FRAMES = {
  sway: 'from{transform:rotate(calc(var(--a)*-1deg))}to{transform:rotate(calc(var(--a)*1deg))}',
  bob: 'from{transform:none}to{transform:translate(calc(var(--x)*1px),calc(var(--y)*1px))}',
  pulse: 'from{transform:none}to{transform:scale(var(--a))}',
  blink: '0%,93%,100%{transform:none}96.5%{transform:scaleY(.08)}',
  fall: '0%{transform:none;opacity:0}8%,86%{opacity:var(--o)}100%{transform:translate(calc(var(--x)*1px),calc(var(--y)*1px)) rotate(calc(var(--a)*1deg));opacity:0}',
  glim: 'from{opacity:var(--a)}to{opacity:var(--o)}',
  spin: 'to{transform:rotate(calc(var(--a)*1deg))}',
  pop: '0%,12%{opacity:0;transform:scale(.5)}24%,88%{opacity:1;transform:none}100%{opacity:0;transform:none}',
};
const ease = p => (p < 0.5 ? 2 * p * p : 1 - (2 - 2 * p) ** 2 / 2);
const there = p => ease(p % 2 < 1 ? p % 2 : 2 - (p % 2)); // 갔다가 돌아오기

function moving(kind, vars, seconds, delay, [ox, oy], timing, children) {
  if (clock === 'still') return g({ opacity: kind === 'fall' ? vars.o : kind === 'glim' ? vars.o : undefined }, ...children);
  if (clock === null) {
    kinds.add(kind);
    const set = Object.entries(vars).map(([k, v]) => `--${k}:${num(v)};`).join('');
    return el('g', { style: `${set}animation:${kind} ${num(seconds)}s ${timing} ${num(-delay)}s infinite${kind === 'sway' || kind === 'bob' || kind === 'pulse' || kind === 'glim' ? ' alternate' : ''};transform-origin:${num(ox)}px ${num(oy)}px` }, ...children);
  }
  const p = (clock + delay) / seconds;
  const q = p % 1;
  const about = t => `translate(${ox} ${oy}) ${t} translate(${-ox} ${-oy})`;
  if (kind === 'sway') return g({ transform: about(`rotate(${(there(p) * 2 - 1) * vars.a})`) }, ...children);
  if (kind === 'bob') return g({ transform: `translate(${there(p) * vars.x} ${there(p) * vars.y})` }, ...children);
  if (kind === 'pulse') return g({ transform: about(`scale(${1 + there(p) * (vars.a - 1)})`) }, ...children);
  if (kind === 'blink') return g({ transform: q > 0.95 && q < 0.98 ? about('scale(1 .08)') : undefined }, ...children);
  if (kind === 'fall') return g({ transform: `translate(${q * vars.x} ${q * vars.y}) ${about(`rotate(${q * vars.a})`)}`, opacity: Math.min(1, q * 12, (1 - q) * 7) * vars.o }, ...children);
  if (kind === 'glim') return g({ opacity: vars.a + there(p) * (vars.o - vars.a) }, ...children);
  if (kind === 'spin') return g({ transform: about(`rotate(${q * vars.a})`) }, ...children);
  return g({ opacity: q < 0.18 || q > 0.94 ? 0 : 1 }, ...children);
}
const SOFT = 'ease-in-out';
/** (x, y)를 축으로 a도만큼 살랑인다 */
export const sway = (a, seconds, x, y, delay, ...c) => moving('sway', { a }, seconds, delay, [x, y], SOFT, c);
export const bob = (x, y, seconds, delay, ...c) => moving('bob', { x, y }, seconds, delay, [0, 0], SOFT, c);
export const pulse = (a, seconds, x, y, delay, ...c) => moving('pulse', { a }, seconds, delay, [x, y], SOFT, c);
export const blink = (seconds, x, y, delay, ...c) => moving('blink', {}, seconds, delay, [x, y], 'linear', c);
export const glim = (from, to, seconds, delay, ...c) => moving('glim', { a: from, o: to }, seconds, delay, [0, 0], SOFT, c);
export const spin = (seconds, x, y, delay, ...c) => moving('spin', { a: 360 }, seconds, delay, [x, y], 'linear', c);
export const pop = (seconds, x, y, delay, ...c) => moving('pop', {}, seconds, delay, [x, y], 'ease-out', c);
export const fall = ({ x = 0, y = 0, turn = 0, o = 1, at = [0, 0] }, seconds, delay, ...c) =>
  moving('fall', { x, y, a: turn, o }, seconds, delay, at, 'linear', c);

/** 장면 함수를 SVG 글로 바꾼다 */
export function draw(scene, mode = null) {
  clock = mode;
  defs = [];
  kinds = new Set();
  serial = 0;
  const body = clean([scene()].flat(9).filter(Boolean).join(''));
  const css = [...kinds].map(kind => `@keyframes ${kind}{${FRAMES[kind]}}`).join('');
  const out = `<svg xmlns="http://www.w3.org/2000/svg" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}">${css ? `<style>${css}@media(prefers-reduced-motion:reduce){*{animation:none!important}}</style>` : ''}${defs.length ? `<defs>${clean(defs.join(''))}</defs>` : ''}${body}</svg>`;
  clock = null;
  return out;
}
export const asUrl = svg => `data:image/svg+xml,${encodeURIComponent(svg)}`;
export const drawKinds = () => kinds.size;
