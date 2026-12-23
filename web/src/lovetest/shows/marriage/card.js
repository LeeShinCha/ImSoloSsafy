// 저장하는 결과 그림: 네 계절 색 띠 위의 점토 무대와 제목, 아래 선반에 일 년 동안 고른 물건 열 개
import { canvas, picture, write } from '../kit.js';

const HUES = [['#e4573d', '#a83420'], ['#f2a93b', '#b36f14'], ['#4f9d8c', '#2a6659'], ['#5a83c9', '#325390']];

export async function drawCard({ title, copy, art, things }) {
  const [el, g] = canvas(1080, 1350);
  const [stage, ...items] = await Promise.all([art, ...things].map(picture));
  const sky = g.createLinearGradient(0, 0, 1080, 0);
  ['#f8c3ce', '#ffe0a0', '#f1ab6d', '#a9c1e0'].forEach((c, i) => sky.addColorStop(i / 3, c));
  g.fillStyle = sky;
  g.fillRect(0, 0, 1080, 1350);
  const glow = g.createRadialGradient(540, 420, 60, 540, 420, 560);
  glow.addColorStop(0, '#fff9ec');
  glow.addColorStop(1, '#fff9ec00');
  g.fillStyle = glow;
  g.fillRect(0, 0, 1080, 1350);
  g.drawImage(stage, 170, 24, 740, 740);

  // 점토 글자: 같은 글자를 조금씩 내려 겹쳐 두께를 만든다
  g.textAlign = 'center';
  const words = title.split(' ');
  const cut = Math.ceil(words.length / 2);
  const rows = title.length > 10 && words.length > 1 ? [words.slice(0, cut).join(' '), words.slice(cut).join(' ')] : [title];
  const size = Math.min(104, ...rows.map(row => 960 / row.length * 1.12));
  let y = 838 + (rows.length === 1 ? 24 : 0);
  rows.forEach((row, r) => {
    g.font = `${size}px mr-jua, sans-serif`;
    let x = 540 - g.measureText(row).width / 2;
    [...row].forEach((c, i) => {
      const wide = g.measureText(c).width;
      const [face, side] = HUES[(i + r) % 4];
      g.save();
      g.translate(x + wide / 2, y);
      g.rotate(((i * 7 + r * 3) % 5 - 2) * 0.022);
      g.shadowColor = '#4a2c2055';
      g.shadowBlur = 16;
      g.shadowOffsetY = 12;
      g.fillStyle = side;
      for (let d = 11; d > 0; d -= 2) { g.fillText(c, 0, d); g.shadowColor = 'transparent'; }
      g.fillStyle = face;
      g.fillText(c, 0, 0);
      g.restore();
      x += wide;
    });
    y += size * 1.16;
  });
  g.fillStyle = '#4a2c20';
  g.font = '37px mr-jua, sans-serif';
  write(g, copy, { x: 540, y: y - size * 0.16 + 24, width: 900, size: 37, line: 1.35, limit: 2 });

  // 선반
  g.fillStyle = '#c98b52';
  g.shadowColor = '#4a2c2066';
  g.shadowBlur = 18;
  g.shadowOffsetY = 10;
  g.beginPath();
  g.roundRect(44, 1218, 992, 30, 15);
  g.fill();
  g.shadowColor = 'transparent';
  g.fillStyle = '#ffffff55';
  g.fillRect(60, 1221, 960, 7);
  items.forEach((item, i) => g.drawImage(item, 40 + i * 99, 1096, 150, 150));
  g.fillStyle = '#4a2c20';
  g.font = '31px mr-jua, sans-serif';
  g.fillText('나는 쏠로싸피 · 결혼 시뮬레이션', 540, 1310);
  return el;
}
