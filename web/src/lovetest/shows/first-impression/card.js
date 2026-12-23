// 저장하는 결과 그림: 코르크판에 압정으로 꽂은 쪽지 한 장
import { canvas, dice, picture, write } from '../kit.js';

const PAPERS = ['#c9452e', '#22395c', '#e2a53b', '#fdf8ec', '#2f7e7a', '#efb4a5', '#2b2522'];
const INK = ['#fdf8ec', '#fdf8ec', '#2b2522', '#c9452e', '#fdf8ec', '#22395c', '#e2a53b'];
const FONTS = ['fi-black', 'fi-serif', 'fi-round'];

export async function drawCard({ title, copy, art }) {
  const [el, g] = canvas(1080, 1350);
  const [cork, photo, pin, torn] = await Promise.all(['assets/fi-cork.webp', art, 'assets/fi-pin.webp', 'assets/fi-torn.webp'].map(picture));
  g.fillStyle = g.createPattern(cork, 'repeat');
  g.fillRect(0, 0, 1080, 1350);
  g.save();
  g.translate(540, 660);
  g.rotate(-0.018);
  g.shadowColor = '#2a160888';
  g.shadowBlur = 34;
  g.shadowOffsetY = 16;
  g.drawImage(torn, -500, -600, 1000, 1200);
  g.shadowBlur = 16;
  g.fillStyle = '#fffdf6';
  g.fillRect(-370, -520, 740, 600);
  g.shadowColor = 'transparent';
  g.drawImage(photo, -340, -492, 680, 626 * 0.88);
  g.textAlign = 'center';
  // 한 글자씩 오려 붙인 제목. 길면 두 줄로 나눈다
  const words = title.split(' ');
  const rows = title.length > 7 && words.length > 1 ? [words.slice(0, Math.ceil(words.length / 2)).join(' '), words.slice(Math.ceil(words.length / 2)).join(' ')] : [title];
  rows.forEach((row, r) => {
    const size = Math.min(118, 860 / row.length);
    [...row].forEach((c, i) => {
      if (c === ' ') return;
      const n = r * 7 + i + title.length;
      const k = Math.floor(dice(n, 3) * 7);
      g.save();
      g.translate((i - (row.length - 1) / 2) * size, 150 + r * 128);
      g.rotate((dice(n) * 14 - 7) * Math.PI / 180);
      g.shadowColor = '#2a160866';
      g.shadowBlur = 8;
      g.shadowOffsetY = 4;
      g.fillStyle = PAPERS[k];
      g.fillRect(-size * 0.48, -56, size * 0.96, 112);
      g.shadowColor = 'transparent';
      g.fillStyle = INK[k];
      g.font = `${size * 0.8}px ${FONTS[k % 3]}, sans-serif`;
      g.textBaseline = 'middle';
      g.fillText(c, 0, 4);
      g.restore();
    });
  });
  g.textBaseline = 'alphabetic';
  g.fillStyle = '#2b2522';
  g.font = '50px fi-hand, cursive';
  const end = write(g, copy, { x: 0, y: 300 + (rows.length - 1) * 118, width: 800, size: 50, line: 1.25, limit: 3 });
  g.fillStyle = '#8a5a3a';
  g.font = '34px fi-hand, cursive';
  g.fillText('From. 가상의 입소 동기', 0, Math.min(end + 62, 556));
  g.drawImage(pin, -50, -620, 110, 110);
  g.restore();
  g.fillStyle = '#fdf8ec';
  g.textAlign = 'center';
  g.font = '36px fi-hand, cursive';
  g.fillText('나는 쏠로싸피 · 첫인상 테스트', 540, 1318);
  return el;
}
