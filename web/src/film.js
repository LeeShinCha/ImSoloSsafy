// 맨 처음에 트는 인트로 영상(15초). 궁궐 문이 열리고, 문지기가 문턱을 넘고, 로고로 끝난다.
// 저절로 틀 수 없는 기기에서도 건너뛰지 않는다. 첫 장면을 띄우고 누르면 재생한다.
import { themeArt } from './theme.js';

const SRC = 'assets/blossom-film.mp4';
const PATIENCE = 6000; // 이만큼 멈춰 있으면 다시 재생하는 버튼을 보여 준다
const FADE = 700; // flow.css의 .intro-film과 같은 값

/** 움직임 줄이기나 데이터 절약을 켠 사람에게는 저절로 틀지 않는다. */
const autoplay = () => !matchMedia('(prefers-reduced-motion: reduce)').matches && !navigator.connection?.saveData;

export const filmHtml = () => `<div class="intro-film">
  <video src="${SRC}" poster="${themeArt('film')}" playsinline preload="${autoplay() ? 'auto' : 'none'}" aria-label="인트로 영상"></video>
  <button type="button" class="intro-film-play" hidden><span aria-hidden="true">▶</span> <span class="intro-film-play-label"></span></button>
  <div class="intro-film-tools">
    <button type="button" class="intro-sound">소리 끄기</button>
    <button type="button" class="intro-film-skip">건너뛰기 <span aria-hidden="true">»</span></button>
  </div>
</div>`;

/** 영상을 튼다. 끝나거나 건너뛰면 done을 한 번 부른다. 바로 끝내는 함수를 돌려준다. */
export function playFilm(root, done) {
  const film = root.querySelector('.intro-film');
  const video = film.querySelector('video');
  const sound = film.querySelector('.intro-sound');
  const play = film.querySelector('.intro-film-play');
  let over = false;
  let timer;
  let copy; // 통째로 받아서 트는 영상 주소
  let broken = false;

  const end = () => {
    if (over) return;
    over = true;
    clearTimeout(timer);
    video.pause();
    film.classList.add('leaving');
    setTimeout(() => {
      film.remove();
      if (copy) URL.revokeObjectURL(copy);
    }, FADE);
    done();
  };
  const offer = label => {
    if (over) return;
    clearTimeout(timer);
    film.querySelector('.intro-film-play-label').textContent = label;
    play.hidden = false;
    sound.hidden = true;
  };
  // 재생이 나아가거나 영상을 받는 동안에는 다시 센다. 안 보이는 탭에서는 브라우저가 멈춰 두므로 기다린다.
  const watch = () => {
    clearTimeout(timer);
    if (over || !play.hidden) return;
    timer = setTimeout(() => (document.hidden ? watch() : offer('영상 이어서 보기')), PATIENCE);
  };
  const refused = e => e.name === 'NotAllowedError'; // 다른 실패는 error 이벤트가 맡는다
  // 처음 온 사람에게는 브라우저가 소리 나는 자동 재생을 막는다. 막히면 소리 없이 틀고, 그것도 막히면 버튼을 보여 준다.
  const start = () => {
    watch();
    video.play().catch(e => {
      if (over || !refused(e)) return;
      video.muted = true;
      video.play().catch(again => refused(again) && offer('영상 보기'));
    });
  };
  video.addEventListener('timeupdate', watch);
  video.addEventListener('progress', watch);
  video.addEventListener('playing', () => {
    play.hidden = true;
    sound.hidden = false;
    watch();
  });
  video.addEventListener('ended', end);
  // 영상을 조금씩 나눠 보내지 못하는 서버에서는 사파리가 틀지 못한다. 한 번은 통째로 받아서 튼다.
  video.addEventListener('error', async () => {
    if (over) return;
    if (!copy) {
      try {
        const response = await fetch(SRC);
        if (!response.ok) throw new Error(response.status);
        copy = URL.createObjectURL(await response.blob());
        if (over) return;
        video.src = copy;
        start();
        return;
      } catch {
        // 아래에서 다시 보기 버튼을 보여 준다.
      }
    }
    broken = true;
    offer('영상을 불러오지 못했어요. 다시 보기');
  });
  video.addEventListener('volumechange', () => {
    sound.textContent = video.muted ? '소리 켜기' : '소리 끄기';
  });
  sound.onclick = () => {
    video.muted = !video.muted;
  };
  play.onclick = () => {
    play.hidden = true;
    sound.hidden = false;
    video.muted = false;
    if (broken) {
      broken = false;
      video.src = copy ?? SRC;
    }
    start();
  };
  film.querySelector('.intro-film-skip').onclick = end;

  if (autoplay()) start();
  else offer('영상 보기');
  return end;
}
