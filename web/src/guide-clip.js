// 문지기를 따라 궁궐 문으로 들어가는 짧은 영상.
// palace-walk-v2.mp4를 허리와 엉덩이 사이에서 잘라 소리 없는 움직이는 webp로 바꿨다.
// 사이트를 띄우는 서버가 png·jpg·webp·gif·js만 내보내서 mp4 대신 webp를 쓴다.
import { themeArt } from './theme.js';

const LENGTH = 6350; // 127장, 1초에 20장
let file;

const wait = ms => new Promise(done => setTimeout(done, ms));

/** 대화하는 동안 미리 받아 둔다. 못 받으면 다음에 다시 시도한다. */
export function prepareClip() {
  if (navigator.connection?.saveData) return;
  file ??= fetch(themeArt('guard-walk'))
    .then(res => (res.ok ? res.blob() : null))
    .catch(() => null)
    .then(blob => blob ?? (file = undefined));
}

/** 준비된 영상을 처음부터 보여 줄 그림으로 만든다. 늦거나 실패하면 null이고, 기존 걷기 화면을 쓴다. */
export async function clipImage(patience = 700) {
  const blob = await Promise.race([file, wait(patience)]);
  if (!blob) return null;
  const img = new Image();
  img.className = 'intro-clip';
  img.alt = '';
  img.draggable = false;
  img.src = URL.createObjectURL(blob); // 주소가 매번 새로 생겨 언제나 첫 장면부터 움직인다
  const shown = await Promise.race([img.decode().then(() => true, () => false), wait(patience)]);
  if (shown) return { img, length: LENGTH };
  URL.revokeObjectURL(img.src);
  return null;
}
