// 맨 처음에 트는 인트로 영상. 재생이 끝나면 다음 화면으로 이어진다.
import { themeArt } from './theme.js';

const PATIENCE = 6000; // 이만큼 멈춰 있으면 기다리지 않고 다음 화면으로 넘어간다
const FADE = 700; // flow.css의 .intro-film과 같은 값

export const filmHtml = () => `<div class="intro-film">
  <canvas width="32" height="18" aria-hidden="true"></canvas>
  <video src="assets/blossom-film.mp4" poster="${themeArt('film')}" playsinline preload="auto" aria-label="인트로 영상"></video>
  <div class="intro-film-tools">
    <button type="button" class="intro-sound">소리 끄기</button>
    <button type="button" class="intro-film-skip">건너뛰기 <span aria-hidden="true">»</span></button>
  </div>
</div>`;

/** 움직임 줄이기나 데이터 절약을 켠 사람은 자동 재생을 건너뛴다. */
export const filmWanted = () =>
  !matchMedia('(prefers-reduced-motion: reduce)').matches && !navigator.connection?.saveData;

/** 영상을 튼다. 끝나거나 건너뛰거나 틀 수 없으면 done을 한 번 부른다. 바로 끝내는 함수를 돌려준다. */
export function playFilm(root, done) {
  const film = root.querySelector('.intro-film');
  const video = film.querySelector('video');
  const sound = film.querySelector('.intro-sound');
  let over = false;
  let timer;

  const end = () => {
    if (over) return;
    over = true;
    clearTimeout(timer);
    clearInterval(glow);
    video.pause();
    film.classList.add('leaving');
    const delay = matchMedia('(prefers-reduced-motion: reduce)').matches ? 0 : FADE;
    setTimeout(done, delay);
  };
  // 재생이 나아갈 때마다 다시 센다. 안 보이는 탭에서는 브라우저가 멈춰 두므로 기다린다.
  const watch = () => {
    clearTimeout(timer);
    if (!over) timer = setTimeout(() => (document.hidden ? watch() : end()), PATIENCE);
  };
  // 세로 화면의 위아래 빈 곳은 지금 장면의 색을 번지게 해서 채운다
  const back = film.querySelector('canvas');
  const glow = setInterval(() => {
    if (video.readyState > 1 && getComputedStyle(back).display !== 'none') {
      back.getContext('2d')?.drawImage(video, 0, 0, back.width, back.height);
    }
  }, 120);

  video.addEventListener('timeupdate', watch);
  video.addEventListener('ended', end);
  video.addEventListener('error', end);
  video.addEventListener('volumechange', () => {
    sound.textContent = video.muted ? '소리 켜기' : '소리 끄기';
  });
  sound.onclick = () => {
    video.muted = !video.muted;
  };
  film.querySelector('.intro-film-skip').onclick = end;

  watch();
  // 처음 온 사람에게는 브라우저가 소리 나는 자동 재생을 막는다. 막히면 소리 없이 틀고 버튼으로 켜게 한다.
  video
    .play()
    .catch(() => {
      if (over) return undefined;
      video.muted = true;
      return video.play();
    })
    .catch(end);
  return end;
}
