// 결과를 세로 그림 한 장(1080×1350)으로 만든다. 이름 같은 개인정보는 넣지 않는다.
const W = 1080;
const H = 1350;
const SERIF = "'Nanum Myeongjo', 'Noto Serif CJK KR', Batang, serif";

const load = src =>
  new Promise((done, fail) => {
    const image = new Image();
    image.onload = () => done(image);
    image.onerror = fail;
    image.src = src;
  });

/** 폭에 맞춰 낱말 단위로 줄을 나눈다. 한 낱말이 길면 글자 단위로 자른다. */
export function wrap(measure, text, width) {
  const lines = [];
  let line = '';
  for (const word of text.split(/\s+/)) {
    const joined = line ? `${line} ${word}` : word;
    if (measure(joined) <= width) {
      line = joined;
      continue;
    }
    if (line) lines.push(line);
    line = '';
    for (const letter of word) {
      if (line && measure(line + letter) > width) {
        lines.push(line);
        line = '';
      }
      line += letter;
    }
  }
  if (line) lines.push(line);
  return lines;
}

export async function resultCard({ test, title, summary, image, spare }) {
  const canvas = document.createElement('canvas');
  canvas.width = W;
  canvas.height = H;
  const g = canvas.getContext('2d');
  g.fillStyle = '#fff4ef';
  g.fillRect(0, 0, W, H);
  const art = await load(image).catch(() => load(spare));
  const box = { x: 70, y: 70, w: W - 140, h: 690 };
  const scale = Math.max(box.w / art.naturalWidth, box.h / art.naturalHeight);
  const [sw, sh] = [box.w / scale, box.h / scale];
  g.drawImage(art, (art.naturalWidth - sw) / 2, (art.naturalHeight - sh) / 4, sw, sh, box.x, box.y, box.w, box.h);
  g.strokeStyle = '#d8a09e';
  g.lineWidth = 3;
  g.strokeRect(36, 36, W - 72, H - 72);
  g.textAlign = 'center';
  let y = 795;
  const write = (text, size, weight, color, limit) => {
    g.font = `${weight} ${size}px ${SERIF}`;
    g.fillStyle = color;
    const all = wrap(t => g.measureText(t).width, text, W - 200);
    const lines = all.slice(0, limit);
    if (all.length > limit) lines[limit - 1] = `${lines[limit - 1].slice(0, -1)}…`;
    for (const line of lines) {
      y += size * 1.4; // 글자 크기만큼 먼저 내려가 앞줄과 겹치지 않게 한다
      g.fillText(line, W / 2, y);
    }
  };
  write(test, 34, 400, '#8a5a68', 1);
  write(title, 68, 700, '#7c355f', 2);
  y += 14;
  write(summary, 36, 400, '#4a3540', 4);
  y = H - 114;
  write('나는 쏠로싸피', 30, 700, '#a35567', 1);
  return new Promise((done, fail) => canvas.toBlob(b => (b ? done(b) : fail(new Error('card'))), 'image/png'));
}

export function download(blob, name) {
  const link = document.createElement('a');
  link.href = URL.createObjectURL(blob);
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 10000);
}
