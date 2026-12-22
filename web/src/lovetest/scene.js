// 장면 하나를 짧은 영상처럼 보여 준다. 뒤에서부터 배경 → 그림 → 앞쪽 그림 → 움직임 → 질문 직전의 순간 → 선택의 반응.
// 그림(webp·png), 움짤(gif·움직이는 webp), 짧은 영상(mp4·webm)을 모두 받는다.
//   { src, alt, stage }                멈춘 그림. stage 는 motion.js 의 연출
//   { …, moving: true, still }        움짤·영상. still 은 멈췄을 때와 움직임 줄이기 설정에서 보일 그림
//   { …, front }                      (선택) 앞쪽에 겹칠 배경이 투명한 그림
//   focus: '50% 25%'                  (선택) 잘릴 때 남길 곳. 얼굴이 위에 있는 그림이 많아 기본은 위쪽이다
import { esc } from '../ui.js';
import { themeArt } from '../theme.js';
import { backdrop } from './backdrop.js';
import { mark, paw } from './props.js';

const isVideo = src => /\.(mp4|webm)(\?|$)/i.test(src);
const reduced = matchMedia('(prefers-reduced-motion: reduce)');
let paused = null; // 누르기 전에는 기기 설정을 따른다
export const stopped = () => paused ?? reduced.matches;

const missing = new Set(); // 못 받은 그림은 다음 화면에서 다시 기다리지 않는다
const heldAt = new Map(); // 영상이 질문 앞에서 멈춘 자리. 답하면 거기서 이어진다

const media = (scene, mode) => {
  if (missing.has(scene.src)) return '';
  if (scene.moving && !stopped() && isVideo(scene.src)) {
    return `<video src="${esc(scene.src)}" poster="${esc(scene.still)}" aria-label="${esc(scene.alt)}" role="img" ${mode === 'ask' ? '' : 'autoplay'} muted loop playsinline></video>`;
  }
  return `<img src="${esc(scene.moving && stopped() ? scene.still : scene.src)}" alt="${esc(scene.alt)}">`;
};

// 휴대폰에서 버벅이지 않게 조각 수를 적게 두고 위치·투명도만 움직인다
const PIECES = {
  petals: 14, leaves: 10, snow: 20, rain: 22, steam: 5, bubbles: 10, fireflies: 11, zzz: 4, sparkle: 10, stars: 16,
  bokeh: 9, cityglow: 16, dust: 14, sunbeam: 3, moon: 2, shadow: 1, dash: 9, clock: 2, paint: 6, typing: 3, fog: 3,
  breeze: 6, candle: 2, torch: 2, waves: 3, banners: 5, floors: 5, code: 12, alarm: 1, traffic: 7, keys: 8, tail: 1,
};
export const MOVES = Object.keys(PIECES);

// 매번 같은 자리에 흩어 놓아 다시 그려도 튀지 않는다
const part = (i, step) => (((i + 1) * step) % 1).toFixed(3);
const pieces = fx =>
  Array.from({ length: PIECES[fx] }, (_, i) => `<i style="--n:${i};--x:${part(i, 0.618)};--y:${part(i, 0.414)};--r:${part(i, 0.732)}"></i>`).join('');

const SOUND = { knock: '똑똑', thud: '쿵', bell: '딩동', flash: '찰칵', flutter: '푸드덕' };
export const BEATS = ['glint', 'door', 'spotlight', 'ripple', 'knock', 'write', 'flash', 'lightsoff', 'lightson', 'paw', 'thud', 'eyes', 'bell', 'flutter', 'flip', 'notify', 'strike', 'link', 'join'];

/**
 * mode: 'play' 먼저 움직이다 질문 앞에서 멈춘다 · 'ask' 이미 멈춘 상태 · 'react' 고른 뒤 이어서 움직인다 · 'loop' 표지·결과
 * door 면 첫 장면에서 그림 앞의 궁문이 열리며 나타난다. reaction 은 장면 위에 뜨는 표시 이름.
 */
export const sceneHtml = (scene, { door = false, mode = 'loop', reaction = '' } = {}) => {
  const { fx, cam, beat } = scene.stage;
  return `<figure class="lt-scene${stopped() ? ' still' : ''}" data-mode="${mode}" data-cam="${cam}" data-beat="${beat}">
    <div class="lt-media"${scene.focus ? ` style="--focus-at:${esc(scene.focus)}"` : ''}>
      <div class="lt-cam"><div class="lt-back">${backdrop(scene.stage)}</div><div class="lt-art">${media(scene, mode)}</div></div>
      ${scene.front ? `<img class="lt-front" src="${esc(scene.front)}" alt="">` : ''}
      <div class="lt-fx" data-fx="${fx}" aria-hidden="true">${pieces(fx)}</div>
      ${mode === 'play' ? `<div class="lt-beat" aria-hidden="true"><i></i><i></i><i></i>${beat === 'paw' ? paw() : ''}${SOUND[beat] ? `<b>${SOUND[beat]}</b>` : ''}</div>` : ''}
      ${reaction ? `<div class="lt-burst" data-mark="${reaction}" aria-hidden="true">${Array.from({ length: 6 }, (_, i) => `<i style="--a:${i * 60 + 15}deg">${mark(reaction)}</i>`).join('')}<b>${mark(reaction)}</b></div>` : ''}
    </div>
    ${door ? `<div class="lt-doors" aria-hidden="true">${`<i style="background-image:url(${themeArt('gate')})"></i>`.repeat(2)}</div>` : ''}
    <button type="button" class="lt-pause"></button>
  </figure>`;
};

// 화면 밖으로 밀려나거나 다른 탭·앱으로 가려지면 멈춘다
const seen = new IntersectionObserver(all => all.forEach(e => e.target.classList.toggle('away', !e.isIntersecting)));
document.addEventListener('visibilitychange', () => {
  document.querySelectorAll('.lt-scene').forEach(figure => {
    figure.classList.toggle('asleep', document.hidden);
    const video = figure.querySelector('video');
    if (document.hidden) video?.pause();
    else if (figure.dataset.mode !== 'ask') video?.play().catch(() => {});
  });
});

/** onStop: 재생 중에 멈추기를 누르면 부른다. */
export function bindScene(root, scene, { onStop } = {}) {
  const figure = root.querySelector('.lt-scene');
  const box = figure.querySelector('.lt-art');
  const button = figure.querySelector('.lt-pause');
  const watch = () => {
    const item = box.firstElementChild;
    figure.classList.toggle('ready', false);
    if (!item) return;
    // 그림이 오기 전과 못 받았을 때는 장면마다 다른 배경이 보인다
    const ready = () => figure.classList.add('ready');
    const video = item.tagName === 'VIDEO';
    item.onerror = () => {
      missing.add(scene.src);
      item.remove();
      figure.classList.remove('ready');
    };
    if (video) {
      item.onloadeddata = () => {
        if (figure.dataset.mode !== 'play') item.currentTime = heldAt.get(scene.src) ?? 0;
        ready();
      };
    } else if (item.complete && item.naturalWidth) ready();
    else item.onload = ready;
  };
  const label = () => {
    button.textContent = stopped() ? '▶ 움직이기' : 'Ⅱ 멈추기';
  };
  figure.querySelector('.lt-front')?.addEventListener('error', e => e.target.remove());
  seen.disconnect();
  seen.observe(figure);
  watch();
  label();
  button.onclick = event => {
    event.stopPropagation();
    paused = !stopped();
    figure.classList.toggle('still', stopped());
    if (scene.moving) {
      box.innerHTML = media(scene, figure.dataset.mode);
      watch();
    }
    label();
    if (stopped()) onStop?.();
  };
  return figure;
}

/** 질문이 나오는 순간: 카메라와 영상을 멈춘다. rush 면 남은 움직임을 빨리 감는다. */
export function holdScene(figure, scene, rush) {
  figure.dataset.mode = 'ask';
  figure.classList.add('hit');
  if (rush) figure.querySelector('.lt-cam').getAnimations().forEach(a => a.updatePlaybackRate(9));
  const video = figure.querySelector('video');
  if (video) {
    video.pause();
    heldAt.set(scene.src, video.currentTime);
  }
}

/** 다음 그림을 미리 받아 넘길 때 비지 않게 한다. 영상은 멈춘 그림만 받는다. */
export function preload(scene) {
  if (scene && !missing.has(scene.src)) new Image().src = scene.moving && (stopped() || isVideo(scene.src)) ? scene.still : scene.src;
}
