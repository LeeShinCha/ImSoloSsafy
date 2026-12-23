// 광장(홈), 연애 캐릭터 도감, 캐릭터 상세, 오늘의 질문, 오늘의 밸런스 게임
import { api } from './api.js';
import { journey } from './journey.js';
import { CHARACTER_CODES, CHARACTERS, characterTags } from '../../app/src/content/characters.ts';
import { DISCLAIMER } from '../../app/src/content/loveTypes.ts';
import { art, busy, characterCard, characterPairs, characterName, characterStory, dateOf, esc, failed, head, icon, sideLink } from './ui.js';
import { fillShelf, lovetestShelf } from './lovetests.js';
import { badge, unseen } from './news.js';
import { cover, EMPTY, matchRate } from './people.js';
import { testTiles } from './plays.js';

const TODAY = 10; // 광장에는 앞의 몇 사람만. 나머지는 추천에서 본다

const faceCard = fresh => p => `<a class="face-card" href="#feed/${esc(p.user_id)}">${fresh.has(String(p.user_id)) ? badge : ''}<img src="${esc(cover(p))}" alt="">
    <strong>${esc(p.name)} <small>${p.age}</small></strong><span>${esc(p.bio || p.reasons?.[0] || matchRate(p) || '')}</span></a>`;

const invite = (title, text, href, label) =>
  `<div class="home-invite"><h2>${esc(title)}</h2><p>${esc(text)}</p><a class="btn primary" href="${href}">${esc(label)}</a></div>`;

/** 광장 맨 위: 오늘 만날 사람. 여기서 보는 것은 '봤다'로 적지 않는다. */
function peopleHtml(feed, couple) {
  if (couple) {
    return `<div class="home-title"><h1>친구 찾기</h1></div>${invite('같이 놀 친구를 찾아볼까요?', '관심사가 비슷한 싸피생을 둘러보고 말을 걸 수 있어요.', '#feed/friends', '친구 찾기')}`;
  }
  const people = feed?.items ?? [];
  const fresh = unseen('feed', people.map(p => p.user_id));
  const [title, text, action] = EMPTY[feed?.empty_reason ?? 'ALL_SEEN'] ?? EMPTY.ALL_SEEN;
  return `<div class="home-title"><h1>오늘 만날 사람${people.length ? ` <em>${people.length}${feed.next_cursor ? '+' : ''}</em>` : ''}</h1>${
    people.length ? sideLink('#feed/map', '맵', 'map') : ''
  }</div>${
    people.length
      ? `<div class="strip">${people.slice(0, TODAY).map(faceCard(fresh)).join('')}<a class="face-more" href="#feed">${icon('people')}추천 모두 보기</a></div>`
      : invite(title, text, ...(action ? [action[1], action[0]] : ['#feed/friends', '친구 찾기']))
  }`;
}

const row = (href, title, text, mine = false) =>
  `<a class="ask-row" href="${href}"><span><strong>${esc(title)}</strong><small${mine ? ' class="mine"' : ''}>${esc(text)}</small></span>${icon('next')}</a>`;

export async function homePage(app) {
  const couple = await journey().then(j => j.relation === 'COUPLE');
  const [mine, daily, feed, game, posts] = await Promise.all([
    api.get('/assessments/love-language/me').catch(() => []),
    api.get('/daily-questions').catch(() => []),
    couple ? null : api.get('/recommendations?peek=true').catch(() => null),
    api.get('/board/daily-balance').catch(() => null),
    api.get('/posts?limit=2').catch(() => []),
  ]);
  const receive = mine.find(r => r.perspective === 'RECEIVE');
  const type = receive?.character;
  const voted = game?.options.find(o => o.idx === game.my_vote);
  app.innerHTML = `<div class="home">
    <section>${peopleHtml(feed, couple)}
      <a class="me-strip" href="${receive ? '#love-result' : '#love-test/RECEIVE'}"><img src="${art(type ?? undefined)}" alt="">
        <span><strong>${type ? characterName(type) : '내 성향 테스트'}</strong><small>${type ? '내 연애 유형' : '20문항으로 나와 맞는 유형을 찾아요'}</small></span>${icon('next')}</a>
    </section>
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
      ${lovetestShelf()}
      <h3 class="tests-more">나를 알아보는 테스트</h3>${testTiles()}</section>
    <section aria-labelledby="homeArchive"><div class="home-title"><h2 id="homeArchive">연애 유형 도감</h2>${sideLink('#archive', '전체 유형')}</div>
      <div class="strip">${CHARACTER_CODES.filter((_, i) => i % 2 === 0)
        .slice(0, 9)
        .map(code => `<a class="type-face" href="#type/${code}"><img src="${art(code)}" alt="">${characterName(code)}</a>`)
        .join('')}</div></section>
  </div>`;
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
