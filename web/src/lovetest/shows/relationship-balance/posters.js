// 문항마다 다른 도형 포스터 12장. draw(u) 의 u 는 0(거의 없다)~3(거의 항상)이고, 끄는 동안에는 사이 값도 들어온다.
// drag: 끄는 방향 — x 오른쪽으로 · y 아래로 · up 위로 · xy 오른쪽 아래로
export const RED = '#e63322';
export const BLUE = '#1f3fd6';
export const YELLOW = '#ffc814';
export const PINK = '#ffa7c4';
export const GREEN = '#0a7d5b';
export const CREAM = '#f3ecdf';
export const BLACK = '#111111';

const f = n => Number(n.toFixed(2));
const circle = (x, y, r, c, more = '') => `<circle cx="${f(x)}" cy="${f(y)}" r="${f(Math.max(0, r))}" fill="${c}" ${more}/>`;
const ring = (x, y, r, c, w) => circle(x, y, r, 'none', `stroke="${c}" stroke-width="${f(w)}"`);
const rect = (x, y, w, h, c, more = '') => `<rect x="${f(x)}" y="${f(y)}" width="${f(Math.max(0, w))}" height="${f(Math.max(0, h))}" fill="${c}" ${more}/>`;
const path = (d, c) => `<path d="${d}" fill="${c}"/>`;
const clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v));
const each = (n, draw) => Array.from({ length: n }, (_, i) => draw(i)).join('');

/** 두 원이 겹친 자리 */
function lens(x1, y1, r1, x2, y2, r2, c) {
  const d = Math.hypot(x2 - x1, y2 - y1);
  if (d >= r1 + r2) return '';
  if (d <= Math.abs(r1 - r2)) return r1 < r2 ? circle(x1, y1, r1, c) : circle(x2, y2, r2, c);
  const a = (r1 * r1 - r2 * r2 + d * d) / (2 * d);
  const h = Math.sqrt(r1 * r1 - a * a);
  const [ux, uy] = [(x2 - x1) / d, (y2 - y1) / d];
  const [mx, my] = [x1 + ux * a, y1 + uy * a];
  const p = [mx - uy * h, my + ux * h];
  const q = [mx + uy * h, my - ux * h];
  return path(`M${p.map(f)}A${r1} ${r1} 0 ${a < 0 ? 1 : 0} 0 ${q.map(f)}A${r2} ${r2} 0 ${d - a < 0 ? 1 : 0} 0 ${p.map(f)}Z`, c);
}
/** 7일 × 4주 달력 */
const month = draw => each(28, i => draw(i % 7, Math.floor(i / 7), 23 + (i % 7) * 51, 98 + Math.floor(i / 7) * 51));
const wedge = (x, y, r, turn, c) => {
  const q = (turn - 90) * (Math.PI / 180);
  return path(`M${x} ${y}V${y - r}A${r} ${r} 0 ${turn > 180 ? 1 : 0} 1 ${f(x + Math.cos(q) * r)} ${f(y + Math.sin(q) * r)}Z`, c);
};

export const POSTERS = [
  { // 답장이 늦으면 채팅창을 다시 연다: 검은 원이 빨간 원으로 다가간다
    bg: YELLOW, ink: BLACK, drag: 'x', hint: '검은 원을 옆으로 끌어 보세요',
    draw: u => { const x = 82 + u * 56; return circle(274, 200, 112, RED) + circle(x, 200, 72, BLACK) + lens(274, 200, 112, x, 200, 72, CREAM); },
  },
  { // 주말 약속을 미뤄 둔다: 한 주씩 내려가며 주말 칸이 비워진다
    bg: BLUE, ink: '#ffffff', drag: 'y', hint: '한 주씩 아래로 쓸어 보세요',
    draw: u => month((d, w, x, y) => {
      const out = d < 5 ? 0 : clamp(u + 1 - w);
      return rect(x, y, 45, 45, d < 5 ? CREAM : YELLOW, d < 5 ? '' : `opacity="${f(1 - out)}"`) + (d < 5 ? '' : circle(x + 22.5, y + 22.5, out * 22, 'none', `stroke="${YELLOW}" stroke-width="4"`));
    }),
  },
  { // 상대가 좋아할지부터 생각한다: 큰 원판이 상대 쪽 색으로 돌아간다
    bg: CREAM, ink: BLACK, drag: 'x', hint: '원판을 옆으로 돌려 보세요',
    draw: u => rect(0, 0, 200, 400, BLACK) + `<g transform="rotate(${f(u * 60)} 200 200)">${path('M200 40A160 160 0 0 0 200 360Z', BLUE)}${path('M200 40A160 160 0 0 1 200 360Z', RED)}</g>` + circle(200, 200, 26, YELLOW),
  },
  { // 연락이 뜸해도 집중한다: 겹쳐 있던 두 원이 떨어져 나와 제 크기를 찾는다
    bg: GREEN, ink: '#ffffff', drag: 'x', hint: '노란 원을 옆으로 떼어 보세요',
    draw: u => { const x = 150 + u * 44; const r = 60 + u * 14; return circle(112, 150, 74, BLACK) + circle(x, 220, r, YELLOW) + lens(112, 150, 74, x, 220, r, PINK); },
  },
  { // 데이트가 취소되면 막막하다: 달력 가운데의 구멍이 커진다
    bg: BLACK, ink: '#ffffff', drag: 'x', hint: '가운데 구멍을 옆으로 넓혀 보세요',
    draw: u => month((d, w, x, y) => rect(x, y, 45, 45, (d + w) % 3 ? PINK : RED)) + circle(200, 197, 30 + u * 48, BLACK) + ring(200, 197, 30 + u * 48, YELLOW, 7),
  },
  { // 내가 좋아하는 것을 편하게 고른다: 내 삼각형이 커진다
    bg: PINK, ink: BLACK, drag: 'up', hint: '빨간 삼각형을 위로 키워 보세요',
    draw: u => { const h = 90 + u * 86; return circle(276, 268, 92, BLUE) + path(`M${f(150 - h * 0.42)} 372H${f(150 + h * 0.62)}L${f(150 + h * 0.06)} ${f(372 - h)}Z`, RED); },
  },
  { // 답장이 짧으면 확인하고 싶다: 짧은 막대 둘레로 물결이 번진다
    bg: RED, ink: BLACK, drag: 'x', hint: '물결을 바깥으로 넓혀 보세요',
    draw: u => each(8, i => { const on = clamp(u * 2.4 + 0.8 - i); return on ? ring(200, 200, 44 + i * 21, i % 2 ? YELLOW : CREAM, on * 10) : ''; }) + rect(168, 188, 64, 24, BLACK),
  },
  { // 친구나 나를 위한 시간을 지킨다: 내 칸이 한 주씩 단단히 채워진다
    bg: CREAM, ink: BLACK, drag: 'y', hint: '한 주씩 아래로 채워 보세요',
    draw: u => month((d, w, x, y) => {
      const on = clamp(u + 1 - w);
      const mine = (d * 3 + w * 2) % 5 < 2;
      return mine ? rect(x, y, 45, 45, 'none', `stroke="${BLACK}" stroke-width="3"`) + rect(x + 22.5 - 22.5 * on, y + 22.5 - 22.5 * on, 45 * on, 45 * on, GREEN) : circle(x + 22.5, y + 22.5, 6, BLACK);
    }),
  },
  { // 내 생각을 접는다: 종이 모서리가 접힌다
    bg: BLUE, ink: '#ffffff', drag: 'xy', hint: '종이 모서리를 안쪽으로 접어 보세요',
    draw: u => { const c = 16 + u * 122; const a = Math.min(c, 320); const over = Math.max(0, c - 320); return path(`M${40 + a} 40H360V360H40V${40 + a}Z`, YELLOW) + path(`M${40 + a} 40V${40 + a}H40Z`, RED) + (over ? path(`M360 ${40 + over}V360H${40 + over}Z`, YELLOW) : '') + circle(306, 306, 22, BLACK); },
  },
  { // 다시 확인받고 싶다: 같은 원이 되풀이된다
    bg: PINK, ink: BLACK, drag: 'x', hint: '원을 옆으로 되풀이해 보세요',
    draw: u => each(8, i => { const n = 7 - i; const on = clamp(u * 2.34 + 1 - n); return on ? circle(78 + n * 35, 200, 64 * on, [BLACK, RED, CREAM, BLUE][n % 4]) : ''; }),
  },
  { // 내 계획부터 취소한다: 겹친 날의 파란 칸이 떨어져 내린다
    bg: YELLOW, ink: BLACK, drag: 'x', hint: '파란 칸을 옆으로 밀어내 보세요',
    draw: u => each(16, i => { const [d, w] = [i % 4, i >> 2]; const x = 46 + d * 80; const y = 46 + w * 80; const off = clamp(u * 1.15 - ((d * 5 + w * 3) % 7) * 0.4); return circle(x + 34, y + 34, 34, RED) + `<g transform="translate(${f(off * 26)} ${f(off * 40)}) rotate(${f(off * 38)} ${x + 30} ${y + 30})" opacity="${f(1 - off)}">${rect(x, y, 52, 52, BLUE)}</g>`; }),
  },
  { // 답이 올 때까지 결정을 미룬다: 기다린 시간이 원을 채운다
    bg: BLACK, ink: '#ffffff', drag: 'x', hint: '시곗바늘을 옆으로 돌려 보세요',
    draw: u => { const turn = 24 + u * 104; return circle(200, 200, 160, BLUE) + wedge(200, 200, 160, turn, CREAM) + `<g transform="rotate(${f(turn)} 200 200)">${rect(192, 26, 16, 188, RED)}</g>` + circle(200, 200, 20, RED) + each(12, i => `<g transform="rotate(${i * 30} 200 200)">${rect(197, 12, 6, 18, YELLOW)}</g>`); },
  },
];

/** 한 장. 도형만 있는 그림이라 읽을 말은 바깥에서 붙인다 */
export const poster = (i, u, more = '') => `<svg viewBox="0 0 400 400" aria-hidden="true" ${more}>${rect(0, 0, 400, 400, POSTERS[i].bg)}${POSTERS[i].draw(u)}</svg>`;

/** 표지: 한 달 달력 위의 두 원 */
export const cover = () => `<svg viewBox="0 0 400 400" aria-hidden="true">${month((d, w, x, y) => rect(x, y, 45, 45, (d * 2 + w * 3) % 7 < 2 ? 'none' : [CREAM, YELLOW, PINK][(d + w * 2) % 3], (d * 2 + w * 3) % 7 < 2 ? `stroke="${CREAM}" stroke-width="3"` : ''))}<g class="rb-a">${circle(142, 200, 92, RED)}</g><g class="rb-b">${circle(262, 200, 92, BLACK)}</g></svg>`;

/** 답한 만큼 모인 큰 포스터 (가로 3장 × 세로 4장) */
export const collage = answers => `<svg viewBox="0 0 1200 1600" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">${each(12, i => {
  const [x, y] = [(i % 3) * 400, Math.floor(i / 3) * 400];
  return answers[i] === undefined ? rect(x + 6, y + 6, 388, 388, 'none', 'stroke="currentColor" stroke-opacity=".35" stroke-width="5"') : poster(i, answers[i], `x="${x}" y="${y}" width="400" height="400"`);
})}</svg>`;
