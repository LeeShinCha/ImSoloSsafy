// 첫 화면: 인트로 영상을 먼저 틀고, 문지기와 두 가지를 이야기한 뒤 20문항으로 넘어간다.
import { filmHtml, filmWanted, playFilm } from './film.js';
import { guardHtml, talker, talkHtml } from './talk.js';
import { themeImage } from './theme.js';

// 같은 탭에서 입장한 뒤에는 하단 링크로 다시 볼 수 있다.
const SEEN = 'solossafy.guide-visit.seen';

const QUESTIONS = [
  () => ['어서 와요! 오늘은 조금 외로운 날인가요?', ['외롭습니다', '아니요, 괜찮아요']],
  ([lonely]) => [
    `${lonely === 0 ? '마침 안에 사람들이 모여 있어요.' : '외롭지 않아도 새 인연은 즐겁잖아요.'} 저를 따라 들어가 볼까요?`,
    ['네, 입장할게요', '구경만 하고 갈게요'],
  ],
];

export function introSeen() {
  try {
    return sessionStorage.getItem(SEEN) === '1';
  } catch {
    return false;
  }
}

export function playIntro() {
  if (document.querySelector('dialog.intro')) return;
  const opener = document.activeElement;
  const motion = matchMedia('(prefers-reduced-motion: reduce)');
  const dialog = document.createElement('dialog');
  dialog.className = 'intro';
  dialog.tabIndex = -1;
  const film = filmWanted();
  dialog.dataset.phase = film ? 'film' : 'dialogue';
  dialog.setAttribute('aria-labelledby', 'introTitle');
  dialog.innerHTML = `<div class="intro-landscape" aria-hidden="true">
      ${themeImage('exterior', 'class="intro-exterior" fetchpriority="high"')}
    </div>
    <div class="intro-heading"><span class="intro-crest" aria-hidden="true">◇</span><h1 id="introTitle">나는 쏠로싸피</h1></div>
    ${guardHtml()}${talkHtml}${film ? filmHtml() : ''}`;
  document.body.append(dialog);
  const talk = talker(dialog);
  const answers = [];
  let skipFilm;
  let leaving;

  const finish = () => {
    try {
      sessionStorage.setItem(SEEN, '1');
    } catch {
      // 세션 저장소가 꺼져 있으면 다음에 다시 보여 준다.
    }
    if (dialog.open) dialog.close();
  };

  let turn = 0; // 이전 질문으로 돌아가면 앞서 기다리던 질문은 무시한다
  const next = async (delay = 120) => {
    const mine = ++turn;
    const [line, options] = QUESTIONS[answers.length](answers);
    const choice = await talk.ask(line, options, `대화 ${answers.length + 1} / ${QUESTIONS.length}`, delay);
    if (mine !== turn || !dialog.open) return;
    answers.push(choice);
    if (answers.length < QUESTIONS.length) {
      next();
      return;
    }
    if (motion.matches) {
      finish();
      return;
    }
    talk.panel.inert = true;
    dialog.dataset.phase = 'arriving'; // 화면이 밝아지며 20문항으로 이어진다
    leaving = setTimeout(finish, 650);
  };

  // 영상이 나오는 동안 Esc는 건너뛰기다
  dialog.addEventListener('keydown', event => {
    if (event.key !== 'Escape' || dialog.dataset.phase !== 'film') return;
    event.preventDefault();
    skipFilm();
  });
  dialog.addEventListener('cancel', event => {
    event.preventDefault();
    if (dialog.dataset.phase === 'film') {
      skipFilm();
    } else if (dialog.dataset.phase === 'dialogue' && answers.length) {
      answers.pop();
      next();
    }
  });
  dialog.addEventListener(
    'close',
    () => {
      talk.stop();
      clearTimeout(leaving);
      dialog.dataset.phase = 'closed';
      skipFilm?.(); // 영상이 남아 있으면 소리까지 멈춘다
      dialog.remove();
      window.scrollTo(0, 0);
      const next = '.gate-stage .intro-actions:not([hidden]) button, .gate-stage .stage-work button, #signupForm [name=email]';
      (document.querySelector(next) ?? opener)?.focus?.({ preventScroll: true });
    },
    { once: true },
  );
  dialog.showModal();
  if (!film) {
    next(440);
    return;
  }
  dialog.focus({ preventScroll: true }); // 버튼에 테두리가 켜진 채로 영상이 시작되지 않게
  skipFilm = playFilm(dialog, () => {
    if (dialog.dataset.phase !== 'film') return;
    dialog.dataset.phase = 'dialogue';
    next(440);
  });
}
