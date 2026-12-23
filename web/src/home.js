// 광장(홈), 연애 캐릭터 도감, 캐릭터 상세, 오늘의 질문, 오늘의 밸런스 게임
import { api } from './api.js';
import { CHARACTER_CODES, CHARACTERS, characterTags } from '../../app/src/content/characters.ts';
import { DISCLAIMER } from '../../app/src/content/loveTypes.ts';
import { art, busy, characterCard, characterPairs, characterName, characterStory, dateOf, esc, failed, head, icon, sideLink } from './ui.js';
import { fillShelf, lovetestShelf } from './lovetests.js';
import { testTiles } from './plays.js';

const FEATURES = [
  {
    id: 'balance', label: '오늘의 밸런스 게임', title: '같은 질문, 다른 마음',
    description: '오늘의 질문에 한 표를 던지고, 다른 사람은 왜 그쪽을 골랐는지 읽어 보세요.',
    link: '#board', action: '밸런스 게임 하러 가기', image: 'balance-history-banner.webp',
  },
  {
    id: 'blind', label: '블라인드 소개팅', title: '첫인상은 대화로',
    description: '실명과 사진을 가리고 시작하는 5대5 소개팅. 별명으로 만나 천천히 대화를 나눠요.',
    link: '#ssagaeting/blind', action: '블라인드 소개팅 보기', image: 'ssagaeting-banner.webp',
  },
  {
    id: 'camp', label: '연애숙려캠프', title: '둘만의 고민, 다른 시선으로',
    description: '혼자 고민을 정리해도, 둘의 이야기를 나란히 적어도 좋아요. 다른 관점에서 사연을 살펴봐요.',
    link: '#camp', action: '연애숙려캠프 가기', image: 'blossom-interior.webp',
  },
  {
    id: 'friends', label: '친구 찾기', title: '함께할 취미, 새로 만날 친구',
    description: '스터디부터 가벼운 산책까지. 관심사가 비슷한 싸피생을 찾아보세요.',
    link: '#feed/friends', action: '친구 찾아보기', image: 'blossom-exterior.webp',
  },
];

const featurePanel = (feature, game, active) => `<div class="plaza-feature" data-topic="${feature.id}" aria-hidden="${!active}"${active ? '' : ' inert'}>
  <div class="plaza-feature-copy">
    <p class="plaza-feature-label">${feature.label}</p>
    <h1>${feature.title}</h1>
    <p>${feature.id === 'balance' && game?.options?.length
      ? `${game.options.map(option => esc(option.label)).join(' · ')}<br>${feature.description}`
      : feature.description}</p>
    <a class="btn love" href="${feature.link}">${feature.action}${icon('next')}</a>
  </div>
  <div class="plaza-feature-image"><img src="assets/${feature.image}" alt="" decoding="async"></div>
</div>`;

const slideNumber = n => String(n).padStart(2, '0');
const slideCount = i => `${slideNumber(i + 1)}/${slideNumber(FEATURES.length)}`;
const featureBanner = game => `<section class="plaza-banner" aria-label="광장 둘러보기">
  <div id="plazaFeature" class="plaza-slides">${FEATURES.map((feature, i) => featurePanel(feature, game, i === 0)).join('')}</div>
  <div class="plaza-feature-nav" role="group" aria-label="광장 배너 조작">
    <span class="plaza-slide-count" data-slide-count>${slideCount(0)}</span>
    <button type="button" data-slide-toggle aria-controls="plazaFeature" aria-label="배너 자동 넘김 일시정지">${icon('pause')}</button>
    <button type="button" data-slide-next aria-controls="plazaFeature" aria-label="다음 배너">${icon('next')}</button>
    <span class="sr-only" role="status" data-slide-status></span>
  </div>
</section>`;

function rotateFeatures(banner) {
  const slides = [...banner.querySelectorAll('.plaza-feature')];
  const count = banner.querySelector('[data-slide-count]');
  const toggle = banner.querySelector('[data-slide-toggle]');
  const announce = banner.querySelector('[data-slide-status]');
  let playing = !matchMedia('(prefers-reduced-motion: reduce)').matches;
  let index = 0;
  let timer;
  const showNext = (manual = false) => {
    slides[index].inert = true;
    slides[index].setAttribute('aria-hidden', 'true');
    index = (index + 1) % slides.length;
    slides[index].inert = false;
    slides[index].setAttribute('aria-hidden', 'false');
    count.textContent = slideCount(index);
    if (manual) announce.textContent = `${count.textContent} ${FEATURES[index].label}`;
  };
  const schedule = () => {
    clearTimeout(timer);
    if (!playing || !banner.isConnected) return;
    timer = setTimeout(() => {
      if (!banner.isConnected) return;
      if (!document.hidden && !banner.matches(':hover, :focus-within')) showNext();
      schedule();
    }, 6000);
  };
  const updateToggle = () => {
    toggle.innerHTML = icon(playing ? 'pause' : 'play');
    toggle.setAttribute('aria-label', playing ? '배너 자동 넘김 일시정지' : '배너 자동 넘김 재생');
  };
  toggle.onclick = () => {
    playing = !playing;
    updateToggle();
    schedule();
  };
  banner.querySelector('[data-slide-next]').onclick = () => {
    showNext(true);
    schedule();
  };
  updateToggle();
  schedule();
}

const row = (href, title, text, mine = false) =>
  `<a class="ask-row" href="${href}"><span><strong>${esc(title)}</strong><small${mine ? ' class="mine"' : ''}>${esc(text)}</small></span>${icon('next')}</a>`;

export async function homePage(app) {
  const [mine, daily, game, posts] = await Promise.all([
    api.get('/assessments/love-language/me').catch(() => []),
    api.get('/daily-questions').catch(() => []),
    api.get('/board/daily-balance').catch(() => null),
    api.get('/posts?limit=2').catch(() => []),
  ]);
  const receive = mine.find(r => r.perspective === 'RECEIVE');
  const type = receive?.character;
  const voted = game?.options.find(o => o.idx === game.my_vote);
  app.innerHTML = `<div class="home">
    ${featureBanner(game)}
    <div class="home-half">
      <section aria-labelledby="homeDaily"><div class="home-title"><h2 id="homeDaily">오늘의 질문</h2></div>${
        daily.length
          ? daily
              .map((q, i) => {
                const answer = q.options.find(o => o.index === q.my_choice);
                return row(`#daily/${i + 1}`, q.body, answer ? `내 답: ${answer.label}` : '아직 답하지 않았어요', Boolean(answer));
              })
              .join('')
          : '<p class="muted">오늘은 준비된 질문이 없어요.</p>'
      }</section>
      <section aria-labelledby="homeTalk"><div class="home-title"><h2 id="homeTalk">지금 이야기 중</h2></div>
        ${game ? row('#board', game.options.map(o => o.label).join(' vs '), voted ? `내 선택: ${voted.label}` : '오늘의 밸런스 게임', Boolean(voted)) : ''}
        ${posts.map(p => row(`#board/posts/${p.id}`, p.title, `익명게시판 · 댓글 ${p.comment_count}`)).join('')}
        ${row('#camp', '연애숙려캠프', '사연을 적으면 AI 판정단이 살펴봐요')}
        ${posts.length ? '' : row('#board/posts', '익명게시판', '첫 글을 남겨 보세요')}
      </section>
    </div>
    <section aria-labelledby="homeTests"><div class="home-title"><h2 id="homeTests">연애 테스트</h2>${sideLink('#play', '전체 보기')}</div>
      <a class="me-strip" href="${receive ? '#love-result' : '#love-test/RECEIVE'}"><img src="${art(type ?? undefined)}" alt="">
        <span><strong>${type ? characterName(type) : '내 성향 테스트'}</strong><small>${type ? '내 연애 유형' : '20문항으로 나와 맞는 유형을 찾아요'}</small></span>${icon('next')}</a>
      ${lovetestShelf()}
      <h3 class="tests-more">나를 알아보는 테스트</h3>${testTiles()}</section>
    <section aria-labelledby="homeArchive"><div class="home-title"><h2 id="homeArchive">연애 유형 도감</h2>${sideLink('#archive', '전체 유형')}</div>
      <div class="strip">${CHARACTER_CODES.filter((_, i) => i % 2 === 0)
        .slice(0, 9)
        .map(code => `<a class="type-face" href="#type/${code}"><img src="${art(code)}" alt="">${characterName(code)}</a>`)
        .join('')}</div></section>
  </div>`;
  rotateFeatures(app.querySelector('.plaza-banner'));
  fillShelf(app, 'home');
}

let archiveGender = 'ALL';
export function archivePage(app) {
  const codes = CHARACTER_CODES.filter(c => archiveGender === 'ALL' || CHARACTERS[c].gender === archiveGender);
  app.innerHTML = `<section class="archive-page">${head('연애 유형 도감', ['#home', '광장'])}
    <p class="muted">받고 싶은 사랑의 언어 상위 두 가지와 성별로 캐릭터가 정해져요.</p>
    <div class="rail" role="group" aria-label="유형 고르기">${[
      ['ALL', '전체'],
      ['MALE', '남자 유형'],
      ['FEMALE', '여자 유형'],
    ]
      .map(([v, l]) => `<button type="button" data-g="${v}" aria-pressed="${v === archiveGender}">${l}</button>`)
      .join('')}</div>
    <div class="grid">${codes.map(c => characterCard(c)).join('')}</div><p class="muted">${esc(DISCLAIMER)}</p></section>`;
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
  app.innerHTML = `<div class="narrow">${head('', ['#archive', '유형 도감'], { character: code })}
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
        `<button type="button" data-choice="${o.index}" aria-pressed="${q.my_choice === o.index}"${locked ? ' disabled' : ''}><span>${esc(o.label)}</span>${
          total ? `<b>${Math.round((100 * (q.choice_counts[o.index] ?? 0)) / total)}%</b>` : ''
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
  app.innerHTML = `<div class="narrow">${head('오늘의 질문', ['#play', '연애 테스트'])}${
    questions.length ? questions.map(() => '<div class="box question"></div>').join('') : '<div class="box">오늘은 준비된 질문이 없어요.</div>'
  }</div>`;
  const boxes = [...app.querySelectorAll('.question')];
  const render = i => {
    const q = questions[i];
    const box = boxes[i];
    box.innerHTML = `<small>${dateOf(q.publish_date)} · 질문 ${i + 1} / ${questions.length}</small><h2>${esc(q.body)}</h2>${optionButtons(q, q.my_choice != null)}<p class="muted">${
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
    app.innerHTML = `<div class="narrow">${head('오늘의 밸런스 게임', ['#play', '연애 테스트'])}
      <p class="muted">오늘 처음 들어올 때 고른 답이에요. 마음이 바뀌면 다시 골라도 돼요.</p>${
        games.length
          ? games
              .map((g, i) => `<div class="box question game" data-game="${i}"><small>${i + 1} / ${games.length}</small><h2>${esc(g.body)}</h2>${optionButtons(g)}<p class="error"></p></div>`)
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
