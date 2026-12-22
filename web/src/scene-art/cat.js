// 그림 속 고양이. 머리 가운데가 (0, 0)이고 앉으면 바닥이 y 168쯤이다.
import { blink, bob, circle, clip, dark, g, light, line, oval, path, place, rect, sway } from './kit.js';

export const FUR = '#f4b069';
const STRIPE = '#dc8743';
const CREAM = '#fff2de';
const INK = '#44283c';
const PINK = '#f39a9a';

const HEAD = 'M0,-46 C36,-46 63,-26 63,6 C63,36 37,50 0,50 C-37,50 -63,36 -63,6 C-63,-26 -36,-46 0,-46Z';
const eyeArt = {
  open: side => g(oval(0, 0, 10.5, 11.5, '#fff7da'), oval(0, 0, 9.4, 10.6, '#c9a23c'), oval(0, 0.6, 7, 9.4, '#2f1b2c'), circle(-3, -3.6, 3, '#fff'), circle(2.8, 3.6, 1.5, '#fff', { opacity: 0.8 })),
  wide: () => g(oval(0, 0, 12.6, 13.4, '#fff7da'), oval(0, 0, 11.6, 12.4, '#d9b14a'), oval(0, 0.4, 9.8, 11, '#2f1b2c'), circle(-3.6, -4.2, 3.6, '#fff'), circle(3.4, 4.2, 1.9, '#fff', { opacity: 0.8 })),
  half: side => g(oval(0, 1, 10.4, 9, '#c9a23c'), oval(2 * side, 1.4, 5.4, 8, '#2f1b2c'), circle(2 * side - 2, -0.6, 2, '#fff'), path('M-13,-12 H13 V-1.4 L-13,-1.4Z', FUR), line('M-11.5,-1.4 H11.5', INK, 3.4)),
  happy: () => line('M-10,4 Q0,-9 10,4', INK, 3.8),
  closed: () => line('M-10,-1 Q0,7 10,-1', INK, 3.6),
};
/** 앞에서 본 얼굴 */
export function face({ eyes = 'open', mouth = 'smile', tilt = 0, fur = FUR, glasses, blush = 0.55, beat = 0, look = [0, 0], back = false, ears = 1 } = {}) {
  const ear = side => g({ transform: `rotate(${side * (1 - ears) * 34} ${side * 36} -34)` }, sway(1.6, 1.7, side * 36, -34, beat + side, path(`M${side * 60},-6 L${side * 57},-60 Q${side * 54},-70 ${side * 45},-63 L${side * 12},-40Z`, fur), back ? path(`M${side * 57},-60 Q${side * 54},-70 ${side * 45},-63 L${side * 36},-56Z`, STRIPE) : path(`M${side * 53},-18 L${side * 51},-52 L${side * 25},-38Z`, '#f8c1b0')));
  const eye = side => place(side * 26 + look[0], 3 + look[1], 1, 0, eyes === 'open' || eyes === 'wide' ? blink(4.6, 0, 0, beat, eyeArt[eyes](side)) : eyeArt[eyes](side));
  return g({ transform: tilt ? `rotate(${tilt})` : undefined }, ear(-1), ear(1), path(HEAD, fur),
    line('M0,-44 V-24 M-14,-42 L-11,-26 M14,-42 L11,-26', STRIPE, 6.4), back ? line('M-58,2 q14,4 24,0 M-56,16 q14,6 24,2 M58,2 q-14,4 -24,0 M56,16 q-14,6 -24,2 M0,-18 V4', STRIPE, 6) : [
      line('M-62,8 l15,1 M-59,21 l13,-2 M62,8 l-15,1 M59,21 l-13,-2', STRIPE, 5), path('M0,14 C10,10 32,14 32,29 C32,43 14,49 0,49 C-14,49 -32,43 -32,29 C-32,14 -10,10 0,14Z', CREAM),
      circle(-41, 22, 8.4, PINK, { opacity: blush }), circle(41, 22, 8.4, PINK, { opacity: blush }), eye(-1), eye(1), path('M-6.4,17 Q0,14.6 6.4,17 Q5,23.4 0,24.6 Q-5,23.4 -6.4,17Z', '#e8788a'),
      mouth === 'smile' ? line('M0,24.6 Q-1,32 -10,31 M0,24.6 Q1,32 10,31', INK, 2.8) : mouth === 'talk' ? [path('M-9,28 Q0,31 9,28 Q9,41 0,42 Q-9,41 -9,28Z', '#a8404f'), oval(0, 38.6, 5, 2.8, '#f39a9a'), line('M0,24.6 Q-1,30 -11,29 M0,24.6 Q1,30 11,29', INK, 2.8)] : mouth === 'flat' ? line('M0,24.6 V29 M-9,33 Q0,28 9,33', INK, 2.8) : line('M0,24.6 V30 M-7,30 H7', INK, 2.8),
      line('M-44,30 L-76,26 M-44,36 L-74,40 M44,30 L76,26 M44,36 L74,40', '#fffaf0', 2, { opacity: 0.95 }),
      glasses ? g(circle(-26, 6, 19, '#dff0ff', { opacity: 0.35 }), circle(26, 6, 19, '#dff0ff', { opacity: 0.35 }), circle(-26, 6, 19, 'none', { stroke: '#7a4a5e', 'stroke-width': 4 }), circle(26, 6, 19, 'none', { stroke: '#7a4a5e', 'stroke-width': 4 }), line('M-7,4 Q0,-1 7,4 M-45,2 L-60,-4 M45,2 L60,-4', '#7a4a5e', 4), line('M-37,-1 l8,-7 M15,-1 l8,-7', '#fff', 3, { opacity: 0.8 })) : '',
    ]);
}
const tailUp = (x, y, r, beat, fur, k = 1) => sway(7, 1.5, x, y, beat, place(x, y, k, r, line('M0,0 C10,-30 -16,-52 -2,-88', dark(fur, 0.02), 21), line('M-6,-40 l11,3 M-9,-58 l11,1', STRIPE, 5.4), line('M-5,-76 L-2,-88', STRIPE, 20)));
const paw = (x, y, r = 0, w = 1) => place(x, y, w, r, oval(0, 0, 17, 11.5, CREAM), line('M-5,2 v7 M5,2 v7', dark(CREAM, 0.2), 2.2));

/** pose: sit | back | loaf | lie | curl | walk | leap | peek */
export function cat({ at: [x, y], s = 1, r = 0, pose = 'sit', flipped, fur = FUR, beat = 0, tail = true, paws, headAt, body = '', ...head }) {
  const f = (hx, hy, more = {}) => bob(0, 2.4, 1.9, beat, place(...(headAt ?? [hx, hy]), 1, 0, face({ fur, beat, ...head, ...more })));
  const art = {
    sit: () => [tail ? sway(6, 1.9, 40, 156, beat, line('M34,154 C86,166 96,126 78,104', dark(fur, 0.05), 20), line('M80,112 L78,104', STRIPE, 19), line('M76,150 l5,11 M90,136 l12,4', STRIPE, 5)) : '',
      path('M0,20 C40,22 54,86 58,132 C61,160 44,168 0,168 C-44,168 -61,160 -58,132 C-54,86 -40,22 0,20Z', fur), path('M0,40 C24,44 26,92 20,120 C14,134 -14,134 -20,120 C-26,92 -24,44 0,40Z', CREAM), line('M-52,104 l17,2 M-55,122 l17,0 M52,104 l-17,2 M55,122 l-17,0', STRIPE, 6),
      oval(-40, 156, 22, 13, dark(fur, 0.05)), oval(40, 156, 22, 13, dark(fur, 0.05)), body,
      paws ?? [line('M-14,104 V156', fur, 25), line('M14,104 V156', fur, 25), line('M0,112 V158', dark(fur, 0.14), 2.6), paw(-15, 161), paw(15, 161)], f(0, 0)],
    back: () => [path('M0,14 C44,18 58,84 62,132 C64,160 46,168 0,168 C-46,168 -64,160 -62,132 C-58,84 -44,18 0,14Z', fur), line('M-24,56 Q0,66 24,56 M-32,80 Q0,92 32,80 M-36,106 Q0,118 36,106', STRIPE, 8), tail ? sway(9, 1.6, 6, 150, beat, line('M4,150 C40,170 46,200 26,232', dark(fur, 0.04), 21), line('M31,222 L26,232', STRIPE, 20), line('M27,176 l14,-6 M33,194 l15,-2', STRIPE, 5.4)) : '', f(0, 0, { back: true })],
    loaf: () => [path('M-6,18 C60,6 110,40 112,84 C113,104 92,108 30,108 C-30,108 -58,106 -58,78 C-58,46 -40,26 -6,18Z', fur), line('M52,28 l-6,20 M74,38 l-8,20 M94,56 l-12,16', STRIPE, 7), tail ? sway(4, 1.8, 92, 96, beat, line('M92,98 C70,112 30,114 6,102', dark(fur, 0.06), 19), line('M18,107 L6,102', STRIPE, 18)) : '', oval(-24, 100, 20, 9, CREAM), oval(16, 101, 20, 9, CREAM), f(0, 0)],
    lie: () => [tail ? sway(8, 1.5, 178, 58, beat, line('M176,60 C214,66 226,44 214,20', dark(fur, 0.05), 20), line('M218,30 L214,20', STRIPE, 19)) : '', path('M0,14 C40,-14 130,-10 176,24 C200,44 192,72 160,74 L20,74 C-20,74 -30,34 0,14Z', fur), path('M40,74 C60,54 120,52 150,74Z', CREAM), line('M84,-3 l-3,20 M108,0 l-4,20 M132,7 l-7,18 M154,18 l-10,16', STRIPE, 7), line('M150,66 L184,74', fur, 23), paw(192, 76), line('M10,58 L-34,70', fur, 24), paw(-44, 72), paws ?? '', f(0, 10)],
    curl: () => [bob(0, -2.2, 2.2, beat, path('M-92,42 C-96,-8 -40,-34 8,-32 C66,-30 102,0 98,42 C95,70 58,78 0,78 C-60,78 -90,70 -92,42Z', fur), line('M18,-28 l-5,22 M42,-22 l-9,22 M64,-8 l-13,20 M82,12 l-17,14', STRIPE, 7.4)), line('M88,50 C70,80 -10,84 -48,66', dark(fur, 0.06), 23), line('M-34,72 L-48,66', STRIPE, 22), line('M20,68 l2,12 M44,64 l5,12', STRIPE, 5), bob(0, -1.4, 2.2, beat, place(-46, 30, 0.94, -10, face({ eyes: 'closed', fur, beat, ...head })))],
    walk: () => [tail ? tailUp(150, 46, 10, beat, fur) : '', line('M118,66 L132,128 M28,74 L16,128', dark(fur, 0.12), 24), path('M0,16 C40,0 118,4 150,28 C170,50 160,90 126,92 C90,98 50,98 20,90 C-14,78 -22,30 0,16Z', fur), path('M20,90 C50,98 90,98 118,93 C96,80 46,78 20,90Z', CREAM), line('M72,6 l-2,22 M96,9 l-4,22 M120,16 l-7,20', STRIPE, 7), line('M104,74 L92,130 M46,78 L56,130', fur, 25), paw(90, 134), paw(58, 134), paw(12, 131, 0, 0.9), paw(134, 131, 0, 0.9), f(-6, 0)],
    leap: () => [tail ? tailUp(158, 40, 62, beat, fur) : '', line('M130,52 L188,86 M118,60 L166,104', dark(fur, 0.08), 23), path('M0,10 C40,-12 120,-6 154,30 C166,52 150,72 118,72 C80,72 40,78 14,66 C-18,52 -20,24 0,10Z', fur), path('M14,66 C44,76 84,72 112,72 C92,58 40,54 14,66Z', CREAM), line('M70,-6 l-2,21 M94,-3 l-4,21 M118,5 l-8,19', STRIPE, 7), line('M16,52 L-46,72 M22,40 L-40,46', fur, 23), paw(-56, 75, 18), paw(-50, 48, 10), paw(196, 90, 30), paw(172, 110, 34), f(0, 0)],
    peek: () => f(0, 0),
  }[pose]();
  const whole = g({ transform: `translate(${x} ${y}) rotate(${r}) scale(${flipped ? -s : s} ${s})` }, art);
  return whole;
}
export const pawPrint = (x, y, s = 1, color = '#d8475a', r = 0) => place(x, y, s, r, oval(0, 5, 9.4, 7.6, color), [[-11, -5, 4], [-4, -10, 4.4], [5, -10, 4.4], [12, -4, 4]].map(([px, py, pr]) => circle(px, py, pr, color)));
export const bird = (x, y, s = 1, color = '#8ea6c9') => bob(0, -5, 0.7, 0, place(x, y, s, 0, path('M-16,2 L-34,10 L-16,12Z', dark(color, 0.2)), oval(0, 0, 19, 15, color), oval(4, 5, 12, 9, '#fff2de'), circle(12, -11, 10.5, color), circle(15, -12.4, 2.2, INK), path('M21,-12 L31,-9 L21,-6Z', '#f0a24a'), path('M-10,-5 C2,-7 6,4 -4,9 C-12,8 -16,0 -10,-5Z', dark(color, 0.14)), line('M0,14 v7 M6,14 v7', '#b57b52', 2)));
export { CREAM, STRIPE, clip, light, paw, rect };
