// 첫 화면: 성문 앞에서 문지기와 두 가지를 이야기하고, 문이 열리면 문지기를 따라 안으로 들어간다.
import { guardHtml, talker, talkHtml } from './talk.js';
import { themeAmbient, themeImage } from './theme.js';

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
  dialog.dataset.phase = 'dialogue';
  dialog.setAttribute('aria-labelledby', 'introTitle');
  dialog.innerHTML = `<div class="intro-landscape" aria-hidden="true">
      ${themeImage('exterior', 'class="intro-exterior" fetchpriority="high"')}
      ${themeImage('interior', 'class="intro-interior"')}
      <div class="intro-gate">
        <div class="intro-gate-leaf intro-gate-left">${themeImage('gate', 'draggable="false"')}</div>
        <div class="intro-gate-leaf intro-gate-right">${themeImage('gate', 'draggable="false"')}</div>
      </div>
      <div class="intro-walk">${themeImage('walk', 'draggable="false"')}</div>
    </div>
    ${themeAmbient()}
    <div class="intro-heading"><span class="intro-crest" aria-hidden="true">◇</span><h1 id="introTitle">나는 쏠로싸피</h1></div>
    ${guardHtml()}${talkHtml}`;
  document.body.append(dialog);
  const talk = talker(dialog);
  const answers = [];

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
    dialog.dataset.phase = 'walking';
    talk.panel.inert = true;
    talk.status.textContent = '문지기와 함께 문 앞으로 가는 중';
  };

  dialog.addEventListener('animationend', event => {
    if (event.animationName === 'guide-walk') {
      dialog.dataset.phase = 'entering';
      talk.status.textContent = '문 안으로 들어가는 중';
    } else if (event.animationName === 'castle-exit') {
      finish();
    }
  });
  dialog.addEventListener('cancel', event => {
    event.preventDefault();
    if (dialog.dataset.phase === 'dialogue' && answers.length) {
      answers.pop();
      next();
    }
  });
  dialog.addEventListener(
    'close',
    () => {
      talk.stop();
      dialog.remove();
      window.scrollTo(0, 0);
      (document.querySelector('#signupForm [name=email]') ?? opener)?.focus?.({ preventScroll: true });
    },
    { once: true },
  );
  dialog.showModal();
  next(440);
}
