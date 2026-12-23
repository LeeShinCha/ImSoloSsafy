// 광장(홈)과 배너 슬라이드, 연애 캐릭터 도감, 캐릭터 상세, 오늘의 질문, 오늘의 밸런스 게임
import { themeAmbient, themeImage } from './theme.js';
import { api } from './api.js';
import { journey } from './journey.js';
import { CHARACTER_CODES, CHARACTERS, characterTags } from '../../app/src/content/characters.ts';
import { DISCLAIMER } from '../../app/src/content/loveTypes.ts';
import { art, artKey, busy, characterCard, characterPairs, characterName, characterStory, esc, failed, head } from './ui.js';
import { fillShelf, lovetestShelf } from './lovetests.js';
import { testTiles } from './plays.js';

const SLIDE_MS = 5000;
const slide = (name, art, guide, place, title, text, body) =>
  `<section class="hero welcome-stage slide" role="group" aria-roledescription="슬라이드" aria-label="${name}">
      ${themeImage(art, 'class="hero-art"')}${guide ? themeImage(guide, `class="slide-guide${guide === 'guard' ? ' full' : ''}"`) : ''}
      <div class="hero-copy"><p class="welcome-location">${place}</p><h2>${title}</h2><p>${text}</p>${body}</div>
    </section>`;
const go = (href, label, primary = false) => `<a class="btn${primary ? ' primary' : ''}" href="${href}">${label}${primary ? ' <span aria-hidden="true">↗</span>' : ''}</a>`;

export async function homePage(app) {
  const [mine, couple, daily] = await Promise.all([
    api.get('/assessments/love-language/me').catch(() => []),
    journey().then(j => j.relation === 'COUPLE'),
    api.get('/daily-questions').catch(() => []),
  ]);
  const receive = mine.find(r => r.perspective === 'RECEIVE');
  const questions = daily.length
    ? `<div class="slide-questions">${daily
        .map((q, i) => {
          const answer = q.options.find(o => o.index === q.my_choice);
          return `<a href="#daily/${i + 1}"><small>질문 ${i + 1}</small><strong>${esc(q.body)}</strong><span>${answer ? `내 답: ${esc(answer.label)}` : '답하러 가기'}</span></a>`;
        })
        .join('')}</div>`
    : '<p>오늘은 준비된 질문이 없어요.</p>';
  app.innerHTML = `<div class="home-destination">
    <div class="home-slider" role="region" aria-roledescription="슬라이드 배너" aria-label="광장 소식">
      <div class="slide-track">
    <section class="hero welcome-stage slide" role="group" aria-roledescription="슬라이드" aria-label="인연의 광장">
      ${themeImage('interior', 'class="hero-art" fetchpriority="high"')}
      <div class="hero-copy">
        <p class="welcome-location">성의 중앙 홀</p>
        <h1>인연의 광장에 <span>오신 걸 환영합니다</span></h1>
        <p>연애 유형을 찾고 새로운 인연을 만나 보세요.</p>
        <div class="welcome-links"><a class="btn primary" href="${couple ? '#feed/friends' : '#feed/map'}">${couple ? '친구 찾기' : '추천 맵 입장'} <span aria-hidden="true">↗</span></a><a class="btn" href="#values">가치관 테스트 하러가기</a>${
          receive?.character
            ? `<a class="btn" href="#love-result">나의 캐릭터 · ${characterName(receive.character)}</a>`
            : '<a class="btn" href="#love-test/RECEIVE">내 성향 테스트</a>'
        }</div>
      </div>
    </section>
    ${slide('오늘의 질문', 'exterior', '', '하루 세 가지', '오늘의 질문은 <span>무엇일까요?</span>', '질문마다 한 번씩 답할 수 있어요.', questions)}
    ${slide('연애숙려캠프', 'gate', 'guard', '세상에 나쁜 인간은 없다', '연애숙려캠프', '사연을 적으면 AI 판정단이 살펴보고, 공개된 사연에는 투표할 수 있어요.', `<div class="welcome-links">${go('#camp', '캠프 입장', true)}</div>`)}
    ${
      couple
        ? slide('친구 추천', 'exterior', 'guide-feed', '새로운 친구', '나와 잘 맞는 <span>친구를 만나 보세요</span>', '관심사가 비슷한 친구를 찾고, 친구 소개도 볼 수 있어요.', `<div class="welcome-links">${go('#feed/friends', '친구 추천 보기', true)}</div>`)
        : slide('추천과 친구 추천', 'exterior', 'guide-feed', '오늘의 인연', '나와 잘 맞는 <span>사람을 만나 보세요</span>', '연애 추천과 친구 추천을 한곳에서 볼 수 있어요.', `<div class="welcome-links">${go('#feed', '추천 보기', true)}${go('#feed/friends', '친구 추천 보기')}</div>`)
    }
    ${slide('익명게시판', 'interior', 'guide-me', '익명으로 나누는 이야기', '익명게시판', '자유, 연애, 고민상담, 밸런스게임 게시판에서 편하게 이야기해요.', `<div class="welcome-links">${go('#board', '게시판 가기', true)}</div>`)}
      </div>
      ${themeAmbient()}
      <div class="slide-controls"><button type="button" data-move="-1" aria-label="이전 슬라이드">‹</button><div class="slide-dots"></div><button type="button" data-move="1" aria-label="다음 슬라이드">›</button><button type="button" class="slide-pause" aria-label="자동 넘김 멈추기">❚❚</button></div>
    </div>
    <div class="home-ledger">
      <section class="home-tests" aria-labelledby="homeTests">
        <div class="home-section-heading"><h2 id="homeTests">다양한 테스트</h2><a href="#play">전체 보기 <span aria-hidden="true">↗</span></a></div>
        ${lovetestShelf()}
        <h3 class="tests-more">나를 알아보는 테스트</h3>
        ${testTiles()}
      </section>
      <section class="home-roster" aria-labelledby="homeArchive">
        <div class="home-section-heading"><h2 id="homeArchive">연애 유형 도감</h2><a href="#archive">전체 유형 보기 <span aria-hidden="true">↗</span></a></div>
        <div class="roster-list">${['M01', 'F03', 'M04', 'F05'].map(code => characterCard(code)).join('')}</div>
      </section>
    </div>
  </div>`;
  startSlider(app.querySelector('.home-slider'));
  fillShelf(app, 'home');
}

/** 5초마다 다음 장으로 넘어간다. 화살표·점·끌기로 직접 넘길 수 있고, 직접 움직이면 그때부터 다시 5초를 센다. */
function startSlider(root) {
  const track = root.querySelector('.slide-track');
  const slides = [...track.children];
  const dots = root.querySelector('.slide-dots');
  const pause = root.querySelector('.slide-pause');
  let now = 0;
  let paused = false;
  let timer;
  dots.innerHTML = slides.map((s, i) => `<button type="button" data-dot="${i}" aria-label="${i + 1}번째: ${s.getAttribute('aria-label')}"></button>`).join('');
  const wait = () => {
    clearTimeout(timer);
    if (paused) return;
    timer = setTimeout(() => {
      if (!root.isConnected) return; // 다른 화면으로 옮겼다
      const reading = root.querySelector('.slide-track a:focus-visible'); // 키보드로 고르는 중이면 넘기지 않는다
      if (!document.hidden && !reading && !drag) show(now + 1);
      else wait();
    }, SLIDE_MS);
  };
  const show = index => {
    now = (index + slides.length) % slides.length;
    track.style.transform = `translateX(${-100 * now}%)`;
    slides.forEach((s, i) => {
      s.inert = i !== now;
    });
    dots.querySelectorAll('button').forEach((b, i) => b.setAttribute('aria-current', String(i === now)));
    wait();
  };
  root.querySelector('.slide-controls').onclick = e => {
    const button = e.target.closest('button');
    if (!button) return;
    if (button === pause) {
      paused = !paused;
      pause.textContent = paused ? '▶' : '❚❚';
      pause.setAttribute('aria-label', paused ? '자동 넘김 시작하기' : '자동 넘김 멈추기');
      wait();
    } else if (button.dataset.move) show(now + Number(button.dataset.move));
    else show(Number(button.dataset.dot));
  };
  let drag = null;
  let moved = false;
  track.addEventListener('dragstart', e => e.preventDefault());
  track.addEventListener('pointerdown', e => {
    if (e.button !== 0) return;
    drag = { x: e.clientX, id: e.pointerId };
    moved = false;
  });
  track.addEventListener('pointermove', e => {
    if (!drag || e.pointerId !== drag.id) return;
    const dx = e.clientX - drag.x;
    if (!moved && Math.abs(dx) < 8) return;
    if (!moved) track.setPointerCapture(drag.id);
    moved = true;
    track.classList.add('dragging');
    track.style.transform = `translateX(calc(${-100 * now}% + ${dx}px))`;
  });
  const drop = e => {
    if (!drag || e.pointerId !== drag.id) return;
    const dx = e.clientX - drag.x;
    drag = null;
    track.classList.remove('dragging');
    if (moved) show(e.type === 'pointerup' && Math.abs(dx) > 50 ? now - Math.sign(dx) : now);
  };
  track.addEventListener('pointerup', drop);
  track.addEventListener('pointercancel', drop);
  track.addEventListener('click', e => moved && (e.preventDefault(), e.stopPropagation(), (moved = false)), true); // 끌어서 넘긴 것은 누른 것이 아니다
  show(0);
}

let archiveGender = 'ALL';
export function archivePage(app) {
  const codes = CHARACTER_CODES.filter(c => archiveGender === 'ALL' || CHARACTERS[c].gender === archiveGender);
  app.innerHTML = `<section class="archive-page">${head('캐릭터 도감', '연애 유형 도감')}
    <div class="archive-directory"><aside class="archive-filters"><p class="archive-place">벚꽃 애정촌</p><p class="muted">받고 싶은 사랑의 언어 상위 두 가지와 성별로 캐릭터가 정해져요.</p>
    <div class="rail" role="group" aria-label="유형 고르기">${[
      ['ALL', '전체'],
      ['MALE', '남자 유형'],
      ['FEMALE', '여자 유형'],
    ]
      .map(([v, l]) => `<button type="button" data-g="${v}" class="${v === archiveGender ? 'active' : ''}" aria-pressed="${v === archiveGender}">${l}</button>`)
      .join('')}</div>
    </aside><div class="archive-results"><div class="grid">${codes.map(c => characterCard(c)).join('')}</div><p class="muted">${esc(DISCLAIMER)}</p></div></div></section>`;
  app.querySelectorAll('[data-g]').forEach(b => {
    b.onclick = () => {
      archiveGender = b.dataset.g;
      archivePage(app);
      app.querySelector('[data-g][aria-pressed="true"]')?.focus();
    };
  });
}

export function typePage(app, code) {
  const c = CHARACTERS[code];
  if (!Object.prototype.hasOwnProperty.call(CHARACTERS, code)) {
    archivePage(app);
    return;
  }
  app.innerHTML = `<div class="narrow">${head('캐릭터 도감', '', '<a href="#archive">유형 도감</a>', code)}
    <article class="box character-detail"><img class="role-emblem" src="${art(code)}" alt=""><div class="tags">${esc(characterTags(code))}</div>
      <h3>성격</h3><p>${characterStory(code, 'personality')}</p><h3>연애할 때</h3><p>${characterStory(code, 'traits')}</p>
      <div class="pair-row">${characterPairs('잘 맞는 캐릭터', c.good)}${characterPairs('맞춰 가면 좋은 캐릭터', c.adjust)}</div></article>
    <p class="muted">${esc(DISCLAIMER)}</p></div>`;
}

/** 보기 버튼. 답하기 전에는 비율을 보여 주지 않는다. */
const optionButtons = (q, locked) => {
  const total = Object.values(q.choice_counts ?? {}).reduce((a, b) => a + b, 0);
  return `<div class="answer-list">${q.options
    .map(
      o =>
        `<button type="button" data-choice="${o.index}" aria-pressed="${q.my_choice === o.index}"${locked ? ' disabled' : ''}>${esc(o.label)}${
          total ? ` · ${Math.round((100 * (q.choice_counts[o.index] ?? 0)) / total)}%` : ''
        }</button>`,
    )
    .join('')}</div>`;
};

/** 오늘의 질문 3개. 질문마다 한 번만 답할 수 있다. */
export async function dailyPage(app, number) {
  let questions;
  try {
    questions = await api.get('/daily-questions');
  } catch (e) {
    app.innerHTML = failed(e);
    return;
  }
  app.innerHTML = `<div class="narrow">${head('Daily question', '오늘의 질문', '<a href="#play">다양한 테스트</a>')}${
    questions.length ? questions.map(() => '<div class="box question"></div>').join('') : '<div class="box">오늘은 준비된 질문이 없어요.</div>'
  }</div>`;
  const boxes = [...app.querySelectorAll('.question')];
  const render = i => {
    const q = questions[i];
    const box = boxes[i];
    box.innerHTML = `<small>${esc(q.publish_date)} · 질문 ${i + 1} / ${questions.length}</small><h2>${esc(q.body)}</h2>${optionButtons(q, q.my_choice != null)}<p class="muted">${
      q.my_choice == null
        ? '한 번만 답할 수 있어요. 답은 다른 사람에게 보이지 않아요.'
        : q.choice_counts
          ? '다른 사람들의 선택이에요.'
          : '참여한 사람이 10명이 넘으면 비율이 보여요.'
    }</p><p class="error"></p>`;
    box.querySelectorAll('[data-choice]').forEach(btn => {
      btn.onclick = () =>
        busy(btn, async () => {
          questions[i] = await api.post('/daily-question/answer', { question_id: q.id, choice: Number(btn.dataset.choice) });
          render(i);
        });
    });
  };
  questions.forEach((_, i) => render(i));
  if (Number(number) > 1) boxes[Number(number) - 1]?.scrollIntoView({ block: 'center' });
}

/** 오늘의 밸런스 게임 3개. 처음 들어올 때 고른 답과 모두의 선택을 보고, 다시 고를 수 있다. */
export async function balancePage(app) {
  let games;
  try {
    games = await api.get('/balance-games/today');
  } catch (e) {
    app.innerHTML = failed(e);
    return;
  }
  const render = () => {
    app.innerHTML = `<div class="narrow">${head('Balance game', '오늘의 밸런스 게임', '<a href="#play">다양한 테스트</a>')}
      <p class="muted">오늘 처음 들어올 때 고른 답이에요. 마음이 바뀌면 다시 골라도 돼요.</p>${
        games.length
          ? games
              .map((g, i) => `<div class="box question" data-game="${i}"><small>${i + 1} / ${games.length}</small><h2>${esc(g.body)}</h2>${optionButtons(g)}<p class="error"></p></div>`)
              .join('')
          : '<div class="box">오늘은 준비된 밸런스 게임이 없어요.</div>'
      }</div>`;
    app.querySelectorAll('[data-game] [data-choice]').forEach(btn => {
      const i = Number(btn.closest('[data-game]').dataset.game);
      btn.onclick = () =>
        busy(btn, async () => {
          games[i] = await api.post('/balance-games/answer', { question_id: games[i].id, choice: Number(btn.dataset.choice) });
          render();
        });
    });
  };
  render();
}
