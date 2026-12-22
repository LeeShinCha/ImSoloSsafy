// 저장하는 결과 그림: 남색 밤에 금 테두리를 두른 아치 창 속 그림과 금박 제목, 아래에 밀랍 봉인 셋
import { canvas, picture, write } from '../kit.js';

export async function drawCard({ title, copy, art, seals }) {
  const [el, g] = canvas(1080, 1350);
  const [scene, ...wax] = await Promise.all([art, ...seals].map(picture));
  const night = g.createLinearGradient(0, 0, 0, 1350);
  night.addColorStop(0, '#0a0f2c');
  night.addColorStop(0.6, '#171a4a');
  night.addColorStop(1, '#070a1e');
  g.fillStyle = night;
  g.fillRect(0, 0, 1080, 1350);
  const gold = g.createLinearGradient(0, 0, 1080, 1350);
  ['#8a6424', '#f8e2a0', '#c08f3a', '#fff2c4', '#a87a2c', '#f0d080'].forEach((c, i) => gold.addColorStop(i / 5, c));

  g.strokeStyle = gold;
  g.save();
  g.globalAlpha = 0.35;
  g.lineWidth = 3;
  for (let i = 0; i < 48; i += 1) {
    const a = i * Math.PI / 24;
    g.beginPath();
    g.moveTo(540 + Math.cos(a) * 380, 450 + Math.sin(a) * 380);
    g.lineTo(540 + Math.cos(a) * 1200, 450 + Math.sin(a) * 1200);
    g.stroke();
  }
  g.restore();
  const arch = d => {
    g.beginPath();
    g.moveTo(170 - d, 850 + d);
    g.lineTo(170 - d, 450);
    g.arc(540, 450, 370 + d, Math.PI, 0);
    g.lineTo(910 + d, 850 + d);
    g.closePath();
  };
  g.save();
  arch(0);
  g.clip();
  g.drawImage(scene, 150, 78, 780, 780);
  g.restore();
  arch(0);
  g.lineWidth = 12;
  g.stroke();
  arch(20);
  g.lineWidth = 3;
  g.stroke();
  g.lineWidth = 8;
  g.strokeRect(34, 34, 1012, 1282);
  g.lineWidth = 2;
  g.strokeRect(50, 50, 980, 1250);

  g.textAlign = 'center';
  g.fillStyle = gold;
  const size = Math.min(92, 900 / title.length * 1.15);
  g.font = `${size}px em-song, serif`;
  g.shadowColor = '#000000aa';
  g.shadowBlur = 14;
  g.shadowOffsetY = 6;
  g.fillText(title, 540, 990);
  g.shadowColor = 'transparent';
  g.fillStyle = '#f4ead2';
  g.font = '37px em-gowun, serif';
  write(g, copy, { x: 540, y: 1062, width: 860, size: 37, line: 1.45, limit: 2 });
  wax.forEach((seal, i) => g.drawImage(seal, 540 + (i - 1) * 128 - 52, 1140, 104, 104));
  g.fillStyle = gold;
  g.font = '30px em-song, serif';
  g.fillText('재혼황후 시뮬레이션', 540, 1284);
  return el;
}
