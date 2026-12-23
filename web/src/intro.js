// 시작 영상이 끝나면 브라우저에 이미 열린 페이지로 이어진다.
import { filmHtml, filmWanted, playFilm } from './film.js';

const SEEN = 'solossafy.intro-video.seen';

export function introSeen() {
  try {
    return sessionStorage.getItem(SEEN) === '1';
  } catch {
    return false;
  }
}

function rememberIntro() {
  try {
    sessionStorage.setItem(SEEN, '1');
  } catch {
    // 세션 저장소를 사용할 수 없는 환경에서도 영상은 닫는다.
  }
}

export function playIntro({ replay = false } = {}) {
  if (document.querySelector('dialog.intro')) return;
  if (!replay && !filmWanted()) {
    rememberIntro();
    return;
  }

  const opener = document.activeElement;
  const dialog = document.createElement('dialog');
  dialog.className = 'intro';
  dialog.tabIndex = -1;
  dialog.dataset.phase = 'film';
  dialog.setAttribute('aria-label', '나는 쏠로싸피 시작 영상');
  dialog.innerHTML = filmHtml();
  document.body.append(dialog);
  dialog.showModal();
  dialog.focus({ preventScroll: true });

  const skip = playFilm(dialog, () => {
    rememberIntro();
    dialog.close();
  });
  dialog.addEventListener('cancel', event => {
    event.preventDefault();
    skip();
  });
  dialog.addEventListener('close', () => {
    skip();
    dialog.remove();
    const next = document.querySelector('.gate-stage .intro-actions:not([hidden]) button, #signupForm [name=email]');
    (next ?? opener)?.focus?.({ preventScroll: true });
  }, { once: true });
}
