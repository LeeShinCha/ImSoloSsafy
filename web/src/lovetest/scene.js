// 질문마다 들어가는 상황 그림. 그림(webp·png), 움짤(gif·움직이는 webp), 짧은 영상(mp4·webm)을 모두 받는다.
//   { src, alt }                       멈춘 그림
//   { src, alt, moving: true, still }  움짤·영상. still 은 멈췄을 때와 움직임 줄이기 설정에서 보일 그림
//   focus: '50% 25%'                  (선택) 잘릴 때 남길 곳. 얼굴이 위에 있는 그림이 많아 기본은 위쪽이다
import { esc } from '../ui.js';
import { themeArt } from '../theme.js';

const isVideo = src => /\.(mp4|webm)(\?|$)/i.test(src);
const reduced = matchMedia('(prefers-reduced-motion: reduce)');
let paused = null; // 누르기 전에는 기기 설정을 따른다
const stopped = () => paused ?? reduced.matches;

const missing = new Set(); // 못 받은 그림은 다음 화면에서 다시 기다리지 않는다
const spare = () => `<img src="${themeArt('interior')}" alt="벚꽃이 핀 궁궐 안">`; // 원래 그림의 설명을 다른 그림에 붙이지 않는다

const media = scene => {
  if (missing.has(scene.src)) return spare();
  if (scene.moving && !stopped() && isVideo(scene.src)) {
    return `<video src="${esc(scene.src)}" poster="${esc(scene.still)}" aria-label="${esc(scene.alt)}" role="img" autoplay muted loop playsinline></video>`;
  }
  return `<img src="${esc(scene.moving && stopped() ? scene.still : scene.src)}" alt="${esc(scene.alt)}">`;
};

/** door 면 그림 앞의 궁문이 열리며 나타난다. */
export const sceneHtml = (scene, { door = false, place = '' } = {}) => `<figure class="lt-scene">
    <div class="lt-media"${scene.focus ? ` style="--focus-at:${esc(scene.focus)}"` : ''}>${media(scene)}</div>
    ${door ? `<div class="lt-doors" aria-hidden="true">${`<i style="background-image:url(${themeArt('gate')})"></i>`.repeat(2)}</div>` : ''}
    ${place ? `<figcaption>${esc(place)}</figcaption>` : ''}
    ${scene.moving ? '<button type="button" class="lt-pause"></button>' : ''}
  </figure>`;

export function bindScene(root, scene) {
  const box = root.querySelector('.lt-media');
  const button = root.querySelector('.lt-pause');
  const watch = () => {
    // 그림을 못 받으면 궁궐 안 그림으로 대신해 빈칸을 남기지 않는다
    const item = box.firstElementChild;
    item.onerror = () => {
      missing.add(scene.src);
      box.innerHTML = spare();
    };
  };
  const label = () => {
    if (button) button.textContent = stopped() ? '▶ 움직이기' : 'Ⅱ 멈추기';
  };
  watch();
  label();
  if (button) {
    button.onclick = () => {
      paused = !stopped();
      box.innerHTML = media(scene);
      watch();
      label();
    };
  }
}

/** 다음 그림을 미리 받아 넘길 때 비지 않게 한다. 영상은 멈춘 그림만 받는다. */
export function preload(scene) {
  if (scene && !missing.has(scene.src)) new Image().src = scene.moving && (stopped() || isVideo(scene.src)) ? scene.still : scene.src;
}
