// 메신저 밖 장면을 그리는 픽셀 아트. 192×128 칸을 네모로 칠하고 1초에 8장씩 다시 그린다.
// 장면 함수: (p, t, s) — p 붓, t 몇 번째 장, s { mood: '' | 'A' | 'B' | 'C'(고른 답), view }
export const W = 192;
export const H = 128;

const INK = '#15172e';
const NIGHT = '#23244a';
const DUSK = '#4b3f7d';
const ROSE = '#e8739a';
const PEACH = '#ffb98a';
const LAMP = '#ffe9a3';
const LIME = '#cdf564';
const PAPER = '#f7f3e8';
const STEEL = '#8f9bb8';
const TEAL = '#2f8f8b';

/** 네모만 칠하는 붓 */
const brush = g => {
  const r = (x, y, w, h, c) => {
    g.fillStyle = c;
    g.fillRect(Math.round(x), Math.round(y), Math.round(w), Math.round(h));
  };
  return { r, many: (n, f) => { for (let i = 0; i < n; i += 1) f(i); } };
};

export const CAST = {
  jian: { skin: '#ffd9bd', hair: '#5a3227', top: '#43c1a5', legs: '#33375f', cut: 'bob' },
  hajun: { skin: '#f3c39c', hair: '#1d1b2b', top: '#5a83e8', legs: '#2b2c48', cut: 'short' },
  minseo: { skin: '#f6cba6', hair: '#c8622d', top: '#f2b632', legs: '#5a4636', cut: 'bun', glasses: true },
  crowd: { skin: '#e7b893', hair: '#3b3550', top: '#7c7fa8', legs: '#2b2c48', cut: 'short' },
};

/** 얼굴 18×17. 표정: calm smile blush shock shy down wink */
function head(p, x, y, who, face, look, blink) {
  const { r } = p;
  r(x + 1, y, 16, 16, who.skin);
  r(x, y + 3, 18, 10, who.skin);
  // 머리카락
  r(x + 1, y - 3, 16, 6, who.hair);
  r(x - 1, y, 20, 4, who.hair);
  if (who.cut === 'bob') { r(x - 2, y + 2, 4, 14, who.hair); r(x + 16, y + 2, 4, 14, who.hair); r(x + 3, y + 3, 6, 2, who.hair); }
  if (who.cut === 'short') { r(x - 1, y + 3, 2, 5, who.hair); r(x + 17, y + 3, 2, 5, who.hair); r(x + 9, y + 3, 7, 2, who.hair); r(x + 5, y - 5, 8, 3, who.hair); }
  if (who.cut === 'bun') { r(x + 5, y - 9, 8, 7, who.hair); r(x - 1, y + 3, 2, 8, who.hair); r(x + 17, y + 3, 2, 8, who.hair); }
  const [l, e] = [x + 4 + look, x + 12 + look];
  const shut = blink || face === 'smile' || face === 'shy';
  if (shut) { r(l - 1, y + 8, 4, 1, INK); r(e - 1, y + 8, 4, 1, INK); if (face === 'smile') { r(l, y + 7, 2, 1, INK); r(e, y + 7, 2, 1, INK); } }
  else if (face === 'shock') { r(l - 1, y + 5, 4, 5, '#fff'); r(e - 1, y + 5, 4, 5, '#fff'); r(l, y + 7, 2, 2, INK); r(e, y + 7, 2, 2, INK); }
  else { const d = face === 'down' ? 1 : 0; r(l, y + 6 + d, 2, 4 - d, INK); r(e, y + 6 + d, 2, 4 - d, INK); }
  if (who.glasses) { const g = '#7a4a2a'; for (const c of [l - 2, e - 2]) { r(c, y + 4, 6, 1, g); r(c, y + 10, 6, 1, g); r(c - 1, y + 5, 1, 5, g); r(c + 6, y + 5, 1, 5, g); } }
  if (face === 'blush' || face === 'shy') { r(x + 2, y + 10, 3, 2, '#f58d8d'); r(x + 13, y + 10, 3, 2, '#f58d8d'); }
  const m = x + 8 + look;
  if (face === 'smile') { r(m - 1, y + 11, 5, 1, INK); r(m, y + 12, 3, 2, '#d3475f'); }
  else if (face === 'shock') r(m, y + 11, 3, 4, '#8b2f42');
  else if (face === 'blush' || face === 'shy') { r(m - 1, y + 12, 1, 1, INK); r(m, y + 13, 3, 1, INK); r(m + 3, y + 12, 1, 1, INK); }
  else if (face === 'down') r(m, y + 13, 3, 1, INK);
  else r(m, y + 12, 3, 1, INK);
}

/** 서 있는 사람. x 가운데, y 발끝. arm: up 손 흔들기, cup 컵, phone 휴대폰, bag */
function person(p, name, x, y, { face = 'calm', look = 0, arm = '', sit = false, walk = 0, bob = 0, t = 0 } = {}) {
  const { r } = p;
  const who = CAST[name];
  const blink = (t + name.length * 7) % 29 === 0;
  const top = y - (sit ? 44 : 56) + bob;
  if (!sit) { r(x - 7, y - 17, 6, 17 - (walk ? 2 : 0), who.legs); r(x + 1, y - 17, 6, 17 - (walk ? 0 : 2 * (walk === 0 ? 0 : 1)), who.legs); r(x - 8, y - 2 - (walk ? 2 : 0), 8, 2, INK); r(x + 1, y - 2, 8, 2, INK); }
  else { r(x - 8, y - 10, 17, 6, who.legs); r(x - 8, y - 6, 6, 6, who.legs); r(x + 3, y - 6, 6, 6, who.legs); }
  r(x - 9, top + 18, 19, 22, who.top);
  r(x - 3, top + 16, 6, 4, who.skin);
  r(x - 1, top + 20, 2, 9, PAPER); r(x - 3, top + 28, 6, 6, PAPER); // 사원증
  const sleeve = (sx, sy, h) => { r(sx, sy, 5, h, who.top); r(sx, sy + h, 5, 4, who.skin); };
  sleeve(x - 13, top + 19, 14);
  if (arm === 'up') { r(x + 9, top + 12, 5, 12, who.top); r(x + 9 + (t % 4 < 2 ? 2 : 0), top + 6, 5, 6, who.skin); }
  else if (arm === 'cup') { r(x + 9, top + 20, 6, 8, who.top); r(x + 12, top + 22, 5, 4, who.skin); r(x + 14, top + 17, 8, 8, '#fff'); r(x + 22, top + 19, 2, 4, '#fff'); }
  else if (arm === 'phone') { r(x + 7, top + 22, 5, 8, who.top); r(x + 3, top + 24, 6, 9, INK); r(x + 4, top + 25, 4, 6, '#9fe8ff'); }
  else sleeve(x + 9, top + 19, 14);
  if (arm === 'bag') { r(x + 6, top + 18, 3, 16, '#80502f'); r(x + 7, top + 32, 11, 11, '#a66a3b'); }
  head(p, x - 9, top, who, face, look, blink);
}

const heart = (p, x, y, c = ROSE) => { p.r(x, y + 1, 3, 3, c); p.r(x + 4, y + 1, 3, 3, c); p.r(x + 1, y, 1, 1, c); p.r(x + 5, y, 1, 1, c); p.r(x + 1, y + 4, 5, 1, c); p.r(x + 2, y + 5, 3, 1, c); p.r(x + 3, y + 3, 1, 4, c); };
const sky = (p, top, low) => { p.r(0, 0, W, H, top); p.many(6, i => p.r(0, 40 + i * 9, W, 9, i % 2 ? low : top)); p.r(0, 90, W, 38, low); };
const stars = (p, t) => p.many(18, i => ((t >> 2) + i) % 7 && p.r((i * 53) % W, (i * 29) % 52, 1, 1, '#fff'));
const towers = (p, t, base = 92, c = NIGHT) => p.many(9, i => {
  const h = 30 + ((i * 37) % 34);
  p.r(i * 23 - 6, base - h, 19, h, c);
  p.many(8, k => ((i * 5 + k * 3 + (t >> 4)) % 4 ? 0 : p.r(i * 23 - 3 + (k % 2) * 8, base - h + 4 + (k >> 1) * 8, 4, 4, LAMP)));
});
const GLYPH = { 0: ['111', '101', '101', '101', '111'], 1: ['010', '110', '010', '010', '111'], 2: ['111', '001', '111', '100', '111'], 3: ['111', '001', '111', '001', '111'], 4: ['101', '101', '111', '001', '001'], 5: ['111', '100', '111', '001', '111'], 6: ['111', '100', '111', '101', '111'], 7: ['111', '001', '010', '010', '010'], 8: ['111', '101', '111', '101', '111'], 9: ['111', '101', '111', '001', '111'], ':': ['000', '010', '000', '010', '000'], '-': ['000', '000', '111', '000', '000'] };
const num = (p, text, x, y, c, s = 2) => [...String(text)].forEach((ch, i) => GLYPH[ch].forEach((row, j) => [...row].forEach((on, k) => on === '1' && p.r(x + (i * 4 + k) * s, y + j * s, s, s, c))));

const pair = view => (view === 'M' ? ['hajun', 'jian'] : ['jian', 'hajun']); // [나, 상대]

const office = (p, t, wall = '#e7cfd6', dark = false) => {
  p.r(0, 0, W, H, wall);
  p.many(3, i => { p.r(12 + i * 62, 8, 46, 34, '#6d5a86'); p.r(14 + i * 62, 10, 42, 30, dark ? NIGHT : PEACH); p.r(14 + i * 62, 26, 42, 14, dark ? '#343569' : ROSE); p.r(34 + i * 62, 10, 2, 30, '#6d5a86'); });
  p.r(0, 100, W, 28, dark ? '#2b2c52' : '#a98ba6');
};
const desk = (p, x, w = 60, glow = '#9fe8ff') => { p.r(x, 92, w, 6, '#7a5168'); p.r(x + 3, 98, 4, 24, '#5d3d52'); p.r(x + w - 7, 98, 4, 24, '#5d3d52'); p.r(x + 16, 70, 28, 19, INK); p.r(x + 18, 72, 24, 14, glow); p.r(x + 27, 89, 6, 3, INK); };

const SCENES = {
  // 표지: 오후 5시 58분, 파티션 양쪽에서 동시에 얼어붙은 두 사람
  cover: (p, t) => {
    office(p, t);
    p.r(82, 5, 28, 16, INK); num(p, '5:58', 83, 9, LIME, 1.6);
    person(p, 'jian', 68, 122, { face: 'shock', look: 1, t, bob: t % 16 < 2 ? -2 : 0 });
    person(p, 'hajun', 124, 122, { face: t % 24 < 12 ? 'shock' : 'shy', look: -1, t, bob: t % 16 < 2 ? -2 : 0 });
    desk(p, 10); desk(p, 122);
    p.r(90, 54, 12, 74, '#cba7b8'); p.r(88, 52, 16, 4, '#8d6a86');
    if (t % 16 < 10) p.many(2, i => { p.r(i ? 123 : 67, 45, 3, 9, ROSE); p.r(i ? 123 : 67, 56, 3, 3, ROSE); });
  },
  elevator: (p, t, { mood, view }) => {
    const floor = mood ? 1 : Math.max(1, 9 - ((t >> 3) % 9));
    p.r(0, 0, W, H, '#565d80'); p.r(18, 14, 156, 106, '#a5aecb'); p.many(5, i => p.r(18 + i * 36, 14, 1, 106, '#8791b2'));
    p.r(18, 84, 156, 3, '#eef1fa'); p.r(18, 118, 156, 10, '#383d5e');
    p.r(74, 1, 44, 13, INK); num(p, floor, 84, 2, '#ff9d5c'); if (!mood && t % 8 < 5) { p.r(100, 4, 6, 2, '#ff9d5c'); p.r(102, 6, 2, 3, '#ff9d5c'); }
    if (!mood) p.many(3, i => p.r(18, ((t * 9 + i * 44) % 130) - 6, 156, 5, '#ffffff33'));
    p.r(160, 52, 11, 26, '#dfe4f3'); p.many(6, i => p.r(162 + (i % 2) * 4, 55 + (i >> 1) * 7, 3, 4, i === 3 ? '#ff9d5c' : STEEL));
    const [me, you] = pair(view);
    const near = mood === 'A' ? 7 : 0;
    person(p, me, 66 + near, 118, { face: { A: 'blush', B: 'smile', C: 'calm' }[mood] ?? 'down', look: 1, arm: 'bag', t });
    person(p, you, 126 - near, 118, { face: { A: 'blush', B: 'smile', C: 'smile' }[mood] ?? 'shy', look: mood ? -1 : 0, t });
    if (mood === 'A' && t % 12 < 8) heart(p, 93, 48);
    if (!mood) { const gap = Math.min(78, t * 7); p.r(18 - gap, 14, 78, 106, '#c6cde2'); p.r(96 + gap, 14, 78, 106, '#c6cde2'); p.r(0, 14, 18, 106, '#565d80'); p.r(174, 14, 18, 106, '#565d80'); }
    else { const gap = Math.max(0, 40 - t * 4); p.r(18, 14, 6 + gap / 4, 106, '#c6cde2'); }
  },
  pantry: (p, t, { mood, view }) => {
    p.r(0, 0, W, H, '#ffe3b8'); p.many(8, i => p.r(i * 24, 62, 23, 14, i % 2 ? '#ffd299' : '#ffc987')); p.r(0, 76, W, 52, '#d98d62'); p.r(0, 74, W, 5, '#fff3da');
    p.r(6, 8, 62, 22, '#c9794f'); p.many(5, i => p.r(10 + i * 11, 13, 8, 12, [ROSE, TEAL, '#f2b632', '#5a83e8', PAPER][i]));
    p.r(10, 36, 32, 38, '#3d3f63'); p.r(14, 41, 24, 6, INK); p.r(33, 43, 2, 2, t % 6 < 3 ? '#ff5d5d' : '#7b2f3d'); p.r(19, 62, 14, 11, '#fff'); if (t % 40 < 28) p.r(25, 50, 2, 12, '#6e3a1f');
    p.many(3, i => p.r(21 + i * 4 + (t + i) % 2, 58 - ((t + i * 5) % 14), 2, 3, '#ffffffb0'));
    p.r(142, 8, 42, 34, '#fff'); p.r(145, 11, 36, 28, '#9cd8f0'); p.r(162, 11, 2, 28, '#fff');
    const [me] = pair(view);
    const x = mood ? 142 : Math.max(142, 206 - t * 5);
    person(p, me, 78, 124, { face: { A: 'smile', B: 'calm', C: 'smile' }[mood] ?? (x > 150 ? 'calm' : 'shock'), look: 1, arm: 'cup', t });
    person(p, 'minseo', x, 124, { face: { A: 'smile', B: 'smile', C: 'shy' }[mood] ?? 'calm', look: -1, arm: 'cup', walk: x > 142 ? t % 2 : 0, t });
    if (mood === 'C') { p.r(108, 92, 10, 8, '#c8622d'); p.r(110, 94, 2, 2, LAMP); p.r(114, 96, 2, 2, LAMP); }
    if (!mood && x === 142 && t % 12 < 8) { p.r(116, 52, 2, 7, INK); p.r(116, 61, 2, 2, INK); }
  },
  fishbread: (p, t, s) => {
    sky(p, DUSK, '#a4587f'); towers(p, t, 96);
    p.r(0, 96, W, 32, '#3b3560');
    p.r(6, 34, 62, 14, '#e0483e'); p.many(5, i => p.r(6 + i * 12, 34, 6, 18, PAPER)); p.r(10, 50, 4, 60, '#7a5168'); p.r(60, 50, 4, 60, '#7a5168'); p.r(6, 82, 62, 30, '#a4552f');
    p.r(12, 74, 50, 8, INK); p.many(3, i => fish(p, 14 + i * 16, 73 - ((t + i * 3) % 12 === 0 ? 3 : 0))); p.many(3, i => p.r(18 + i * 17, 66 - ((t + i * 4) % 16), 3, 3, '#ffffff80'));
    p.many(3, i => p.r(74 + i * 40, 30, 2, 2, LAMP));
    meet(p, t, s, 88, 124, 168);
    if (s.mood === 'A') fish(p, 152, 86);
  },
  bookstore: (p, t, s) => {
    p.r(0, 0, W, H, '#7a4a3c'); p.many(4, j => { p.r(0, 26 + j * 24, W, 3, '#4c2b28'); p.many(24, i => p.r(i * 8 + 1, 8 + j * 24 + ((i * 5 + j) % 5), 6, 18 - ((i * 5 + j) % 5), ['#d95d5d', '#e8b04a', '#4c9a8c', '#5b6fb5', PAPER][(i * 3 + j) % 5])); });
    p.r(0, 98, W, 30, '#b5795a'); p.r(84, 0, 24, 8, INK); p.r(78, 8, 36, 5, LAMP); p.many(5, i => p.r(80 + i * 7, 13 + i % 2 * 3, 2, 2, '#ffe9a388'));
    p.many(5, i => p.r((i * 41 + t) % W, (i * 23 + (t >> 1)) % 90, 1, 1, LAMP));
    meet(p, t, s, 58, 98, 152);
    if (s.mood !== 'C') { p.r(130, 88, 9, 12, '#e8b04a'); p.r(132, 91, 5, 1, PAPER); }
  },
  river: (p, t, s) => {
    sky(p, '#7cc9ea', '#c9ecf2'); p.r(150, 10, 14, 14, '#fff3b5'); p.many(2, i => { const x = ((t >> 1) + i * 90) % 220 - 20; p.r(x, 16 + i * 10, 22, 5, '#fff'); p.r(x + 5, 12 + i * 10, 11, 5, '#fff'); });
    p.r(0, 46, W, 4, '#6c7aa5'); p.many(8, i => p.r(i * 26 + 4, 50, 5, 14, '#56638d')); p.r(0, 62, W, 20, '#3f8fc0'); p.many(12, i => p.r((i * 31 + t) % W, 66 + (i % 3) * 5, 9, 1, '#d8f3ff')); p.r(0, 82, W, 46, '#8bc26a'); p.r(0, 100, W, 28, '#e6cf9d');
    p.many(3, i => { const x = W + 30 - ((t * 5 + i * 34) % (W + 80)); if (!s.mood) person(p, 'crowd', x, 108 + i * 2, { walk: (t + i) % 2, look: -1, t }); });
    meet(p, t, s, 58, 98, 158);
  },
  busstop: (p, t, { mood, view }) => {
    sky(p, NIGHT, '#3a3569'); stars(p, t); towers(p, t, 88, '#1b1c3b'); p.r(0, 96, W, 32, '#2c2b4c'); p.r(0, 96, W, 3, '#54507c');
    const bx = (t * 6) % 460 - 90; p.r(bx, 58, 84, 36, TEAL); p.r(bx + 4, 63, 76, 14, LAMP); p.many(5, i => p.r(bx + 18 + i * 15, 63, 2, 14, TEAL)); p.r(bx + 12, 90, 11, 8, INK); p.r(bx + 60, 90, 11, 8, INK);
    p.r(30, 26, 4, 96, STEEL); p.r(158, 26, 4, 96, STEEL); p.r(24, 20, 144, 7, STEEL); p.r(34, 27, 124, 70, '#cfe2ff22');
    p.r(60, 28, 72, 26, INK); num(p, '37', 65, 30, '#ff9d5c'); num(p, mood ? 1 : 1 + ((t >> 5) % 3), 121, 30, LIME); num(p, '42', 65, 42, '#ff9d5c'); num(p, 4, 121, 42, LIME);
    p.r(40, 104, 112, 5, '#a66a3b'); p.r(48, 109, 4, 14, '#6d4227'); p.r(140, 109, 4, 14, '#6d4227');
    const [me, you] = pair(view); const near = { A: 6, B: 8, C: 10 }[mood] ?? 0;
    person(p, me, 74 + near, 122, { sit: true, face: { A: 'smile', B: 'blush', C: 'calm' }[mood] ?? 'calm', look: mood ? 1 : 0, t });
    person(p, you, 118 - near, 122, { sit: true, face: { A: 'smile', B: 'smile', C: 'smile' }[mood] ?? 'down', look: -1, t });
    if (mood === 'C') { p.r(88, 92, 16, 12, PAPER); p.many(3, i => p.r(90, 94 + i * 3, 12, 1, STEEL)); }
    if (mood === 'B' && t % 12 < 8) heart(p, 93, 62);
  },
  building: (p, t, { mood, view }) => {
    sky(p, '#3f3a78', '#c5648a'); stars(p, t); towers(p, t, 88, '#2d2a5b'); p.r(48, 4, 96, 104, '#38345f'); p.many(28, i => p.r(54 + (i % 7) * 12, 9 + (i >> 2) % 4 * 13, 8, 8, i * 5 % 29 < 26 - ((t >> 3) % 22) ? LAMP : '#4e497d'));
    p.r(78, 68, 36, 40, LAMP); p.r(95, 68, 2, 40, '#a88a4f'); p.r(0, 108, W, 20, '#4a3f6d'); p.r(160, 40, 3, 70, INK); p.r(154, 36, 15, 6, LAMP); p.r(148, 42, 27, 66, '#ffe9a322');
    if (!mood) p.many(3, i => { const x = i % 2 ? 160 + t * 3 + i * 14 : 30 - t * 3 - i * 14; if (x > -20 && x < 212) person(p, i ? 'crowd' : 'minseo', x, 112, { walk: t % 2, arm: 'bag', t }); });
    const [me, you] = pair(view); const near = { A: 14, B: 4, C: -8 }[mood] ?? 0;
    person(p, me, 66 + near, 124, { face: { A: 'smile', B: 'smile', C: 'calm' }[mood] ?? 'blush', look: 1, arm: mood === 'C' ? 'up' : '', t });
    person(p, you, 126 - near, 124, { face: { A: 'smile', B: 'blush', C: 'calm' }[mood] ?? 'shy', look: -1, t });
    if (mood === 'A') p.many(5, i => heart(p, 66 + i * 14, 58 - ((t * 2 + i * 9) % 40), i % 2 ? ROSE : LIME));
  },
  // 결과
  r1: (p, t, { view }) => {
    sky(p, ROSE, PEACH); p.many(10, i => heart(p, (i * 43) % W, H - ((t * 2 + i * 23) % 140), i % 2 ? '#fff' : LIME));
    p.r(112, 14, 62, 104, INK); p.r(116, 20, 54, 90, PAPER); p.r(120, 26, 30, 10, '#d9dcec'); p.r(134, 42, 32, 12, LIME); p.r(130, 60, 36, 12, LIME); heart(p, 145, 63); p.r(120, 96, 34, 8, '#d9dcec'); p.r(157, 95, 10, 10, t % 8 < 4 ? '#5a83e8' : ROSE);
    person(p, pair(view)[0], 58, 126, { face: 'smile', arm: 'phone', look: 1, bob: t % 8 < 4 ? 0 : -2, t });
  },
  r2: (p, t, { view }) => {
    p.r(0, 0, W, H, '#dfe4ee'); p.many(2, i => { p.r(8 + i * 92, 16, 84, 44, INK); p.many(5, k => p.r(8 + i * 92 + ((k * 31 + 84 * 9 - t * 6) % 84 + 84) % 84, 20 + k * 7, Math.min(10, 84), 3, [LAMP, '#5a83e8', ROSE][k % 3])); });
    p.r(92, 14, 8, 48, '#dfe4ee'); p.r(176, 14, 16, 48, '#dfe4ee'); p.r(0, 6, W, 3, STEEL); p.many(6, i => { p.r(18 + i * 31 + (t % 8 < 4 ? 0 : 1), 9, 2, 9, STEEL); p.r(15 + i * 31 + (t % 8 < 4 ? 0 : 1), 18, 8, 6, PAPER); });
    p.r(0, 84, W, 24, TEAL); p.r(0, 104, W, 8, '#1f6865'); p.r(0, 112, W, 16, '#9aa3bb');
    const [me, you] = pair(view); person(p, me, 82, 122, { sit: true, face: 'smile', look: 1, t, bob: t % 8 < 4 ? 0 : 1 }); person(p, you, 108, 122, { sit: true, face: 'blush', look: -1, t, bob: t % 8 < 4 ? 1 : 0 });
  },
  r3: (p, t, { view }) => {
    sky(p, '#f58b6c', '#ffd08a'); towers(p, t, 100, '#8a4a72'); p.r(0, 100, W, 28, '#5a3a62'); p.r(93, 46, 6, 80, INK); p.r(78, 14, 36, 36, INK); p.r(81, 17, 30, 30, PAPER); p.r(95, 20, 2, 13, INK); p.r(95, 32, 2, 11, INK); p.r(95, 31, 2, 2, ROSE);
    const x = Math.min(24, t * 2); const [me, you] = pair(view); person(p, me, 36 + x, 124, { face: 'smile', look: 1, arm: 'bag', walk: x < 24 ? t % 2 : 0, t }); person(p, you, 156 - x, 124, { face: 'smile', look: -1, arm: 'up', walk: x < 24 ? t % 2 : 0, t });
  },
  r4: (p, t, { view }) => {
    sky(p, '#171a3a', '#2d2a5b'); stars(p, t); towers(p, t, 92, '#10122b'); p.r(0, 100, W, 28, '#24224a'); p.r(94, 20, 4, 104, STEEL); p.r(86, 14, 20, 8, LAMP); p.many(6, i => p.r(88 - i * 6, 22 + i * 16, 16 + i * 12, 16, '#ffe9a31f'));
    const [me, you] = pair(view); person(p, me, 66, 124, { face: 'blush', look: 1, t }); person(p, you, 126, 124, { face: 'smile', look: -1, t });
    p.r(130, 34, 44, 20, PAPER); p.r(134, 39, 30, 3, STEEL); p.r(134, 46, 20, 3, STEEL); if (t % 10 < 7) num(p, 1, 121, 44, LIME, 2);
  },
  r5: (p, t, { view }) => {
    office(p, t, '#fdf0d5'); p.many(3, i => { p.r(14 + i * 62, 10, 42, 30, '#a6dcf2'); p.r(34 + i * 62, 10, 2, 30, '#6d5a86'); });
    p.r(76, 78, 40, 4, '#7a5168'); p.r(80, 82, 4, 40, '#5d3d52'); p.r(108, 82, 4, 40, '#5d3d52'); p.r(90, 66, 12, 12, TEAL); p.many(5, i => p.r(86 + i * 4, 54 + (i % 2) * 5, 5, 12, '#5fae5a'));
    const [me, you] = pair(view); person(p, me, 44, 124, { face: 'smile', look: 1, arm: 'cup', t }); person(p, you, 142, 124, { face: 'smile', look: -1, arm: t % 40 < 20 ? 'up' : 'cup', t });
  },
};

function fish(p, x, y) {
  p.r(x + 1, y, 9, 6, '#d98a35'); p.r(x, y + 1, 11, 4, '#e8a24a'); p.r(x + 11, y, 3, 6, '#d98a35'); p.r(x + 2, y + 2, 1, 1, INK); p.r(x + 5, y + 2, 1, 2, '#b46a22'); p.r(x + 8, y + 2, 1, 2, '#b46a22');
}

/** 5장: 둘이 있는 곳에 민서가 나타난다 */
function meet(p, t, { mood, view }, a, b, c) {
  const [me, you] = pair(view);
  const x = mood === 'C' ? c + t * 2 : Math.max(c, 214 - t * 4);
  person(p, me, a, 124, { face: { A: 'smile', B: 'blush', C: 'smile' }[mood] ?? 'shock', look: 1, arm: mood === 'A' ? 'up' : '', t });
  person(p, you, b, 124, { face: { A: 'smile', B: 'smile', C: 'smile' }[mood] ?? 'shock', look: mood === 'B' ? -1 : 1, t });
  if (x < 212) person(p, 'minseo', x, 124, { face: 'smile', look: -1, arm: 'up', walk: x > c ? t % 2 : 0, t });
}

/** 장면 번호(0부터)에 맞는 그림. 5장은 3장에서 고른 약속 장소를 따른다. */
export const sceneName = (step, third) => ({ 1: 'elevator', 3: 'pantry', 4: { A: 'fishbread', B: 'bookstore', C: 'river' }[third], 8: 'busstop', 9: 'building' })[step];
export const SCENE_NAMES = Object.keys(SCENES);

const paint = (canvas, name, t, state) => {
  const g = canvas.getContext('2d');
  g.imageSmoothingEnabled = false;
  g.clearRect(0, 0, W, H);
  SCENES[name](brush(g), t, state);
};

/** canvas 에 장면을 계속 그린다. still 이면 움직임이 끝난 한 장만. 화면에서 사라지면 스스로 멈춘다. */
export function play(canvas, name, state, still) {
  canvas.width = W;
  canvas.height = H;
  let t = 0;
  let last = 0;
  const live = { state, set(next) { live.state = { ...live.state, ...next }; t = 0; if (still) paint(canvas, name, 60, live.state); } };
  if (still) {
    paint(canvas, name, 60, state);
    return live;
  }
  paint(canvas, name, 0, state);
  const tick = now => {
    if (!canvas.isConnected) return;
    if (now - last >= 125) {
      last = now;
      paint(canvas, name, t, live.state);
      t += 1;
    }
    requestAnimationFrame(tick); // 다른 탭에 가려지면 브라우저가 멈춰 준다
  };
  requestAnimationFrame(tick);
  return live;
}

/** 저장할 그림에 쓰는 한 장 */
export function still(name, state) {
  const canvas = document.createElement('canvas');
  canvas.width = W;
  canvas.height = H;
  paint(canvas, name, 60, state);
  return canvas;
}

/** 대화 옆 얼굴 24×24 */
export function face(canvas, name, mood = 'calm') {
  canvas.width = 24;
  canvas.height = 24;
  const p = brush(canvas.getContext('2d'));
  p.r(0, 0, 24, 24, { jian: '#ffd3df', hajun: '#c6d8ff', minseo: '#fff0b8' }[name] ?? '#d9dcec');
  p.r(2, 21, 20, 3, CAST[name].top);
  head(p, 3, 6, CAST[name], mood, 0, false);
}

const calendarBack = p => { p.r(8, 5, 32, 26, PAPER); p.r(8, 5, 32, 6, ROSE); p.many(8, i => p.r(11 + (i % 4) * 7, 14 + (i >> 2) * 8, 5, 5, '#d9dcec')); };
const STICKERS = {
  fish: p => p.many(3, i => fish(p, 3 + i * 15, 12 + (i % 2) * 6)),
  map: p => { p.r(4, 4, 40, 28, '#cfe8c8'); p.r(4, 16, 40, 4, '#fff'); p.r(20, 4, 4, 28, '#fff'); p.r(30, 22, 14, 10, '#9cd8f0'); p.r(29, 7, 7, 7, ROSE); p.r(31, 14, 3, 5, ROSE); p.r(31, 9, 3, 3, '#fff'); },
  bridge: p => { p.r(0, 0, 48, 36, '#9cd8f0'); p.r(0, 24, 48, 12, '#3f8fc0'); p.r(0, 16, 48, 3, INK); p.many(4, i => p.r(6 + i * 11, 19, 3, 9, INK)); p.many(2, i => p.r(13 + i * 20, 5, 2, 12, INK)); p.r(36, 3, 6, 6, LAMP); },
  spoon: p => { calendarBack(p); p.r(31, 11, 7, 9, '#7d88a8'); p.r(33, 19, 3, 11, '#7d88a8'); },
  moon: p => { p.r(0, 0, 48, 36, NIGHT); p.r(18, 7, 14, 20, LAMP); p.r(15, 10, 20, 14, LAMP); p.r(24, 7, 12, 14, NIGHT); p.many(7, i => p.r((i * 13) % 46, (i * 17) % 32, 1, 1, '#fff')); },
  call: p => { p.r(8, 3, 32, 30, TEAL); p.r(14, 9, 6, 9, '#fff'); p.r(17, 16, 6, 6, '#fff'); p.r(21, 20, 11, 6, '#fff'); p.r(29, 7, 2, 5, LIME); p.r(33, 9, 2, 5, LIME); },
  check: p => { p.r(6, 2, 36, 32, PAPER); p.many(4, i => { p.r(10, 5 + i * 7, 5, 5, i < 3 ? TEAL : '#fff'); p.r(10, 5 + i * 7, 5, 1, INK); p.r(19, 7 + i * 7, 18, 2, STEEL); }); },
  meal: p => { p.r(4, 14, 40, 8, '#d95d5d'); p.r(8, 22, 32, 9, '#b23f45'); p.r(8, 11, 32, 5, LAMP); p.many(5, i => p.r(10 + i * 6, 9 + (i % 2) * 3, 4, 3, i % 2 ? '#5fae5a' : PEACH)); p.r(34, 0, 2, 14, '#7a5168'); p.r(39, 0, 2, 14, '#7a5168'); },
  charger: p => { p.r(4, 8, 14, 16, PAPER); p.r(7, 3, 2, 5, STEEL); p.r(13, 3, 2, 5, STEEL); p.r(10, 24, 2, 8, INK); p.r(10, 31, 22, 2, INK); p.r(30, 6, 14, 26, INK); p.r(32, 9, 10, 19, '#303560'); p.r(33, 25, 8, 2, '#ff5d5d'); },
  thumb: p => { p.r(12, 16, 7, 15, '#5a83e8'); p.r(19, 15, 17, 16, '#ffd08a'); p.r(20, 4, 7, 12, '#ffd08a'); p.r(33, 19, 4, 2, '#d99a56'); p.r(33, 24, 4, 2, '#d99a56'); },
  desk: p => { p.r(0, 0, 48, 36, '#e7cfd6'); p.r(4, 16, 40, 5, '#7a5168'); p.r(8, 21, 3, 15, '#5d3d52'); p.r(38, 21, 3, 15, '#5d3d52'); p.r(17, 25, 15, 11, CAST.hajun.hair); p.r(21, 22, 7, 4, CAST.hajun.hair); },
  code: p => { p.r(2, 2, 44, 32, INK); p.many(5, i => p.r(6 + (i % 2) * 5, 6 + i * 5, 14 + (i * 7) % 18, 2, [LIME, ROSE, '#9cd8f0'][i % 3])); p.r(33, 23, 8, 2, TEAL); },
  pages: p => p.many(3, i => { p.r(4 + i * 12, 3 + i * 3, 18, 24, i % 2 ? '#e8e2cf' : PAPER); p.many(4, k => p.r(7 + i * 12, 7 + i * 3 + k * 5, 11, 1, STEEL)); }),
};
// 상대가 답장과 함께 보내거나, 답장에 나온 물건
const WITH = {
  '01-B': 'desk', '01-C': 'thumb', '03-A': 'fish', '03-B': 'map', '03-C': 'bridge', '06-A': 'code', '06-B': 'pages', '06-C': 'check',
  '07-A': 'spoon', '07-B': 'moon', '07-C': 'call', '08-C': 'meal', '08-B-later': 'pages', '08-C-later': 'charger',
};
export const stickerOf = (id, view) => (id.endsWith('01-B') && view === 'M' ? undefined : WITH[id.replace('office-romance-', '')]);
export function sticker(canvas, name) {
  canvas.width = 48;
  canvas.height = 36;
  STICKERS[name](brush(canvas.getContext('2d')));
}
