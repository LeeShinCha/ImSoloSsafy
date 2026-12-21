// 광장(홈), 연애 캐릭터 도감, 캐릭터 상세, 오늘의 질문
import { api } from './api.js';
import { CHARACTER_CODES, CHARACTERS, characterTags, withIeyo } from '../../app/src/content/characters.ts';
import { DISCLAIMER } from '../../app/src/content/loveTypes.ts';
import { art, busy, characterCard, characterChip, esc, head } from './ui.js';

/** 밸런스 게임 하나 (서버 문항을 날짜마다 돌려 보여 준다). 다시 고르면 답이 바뀐다. */
async function balanceBox() {
  let games = [];
  try {
    games = await api.get('/balance-games');
  } catch {
    games = [];
  }
  if (!games.length) {
    return { html: '', bind: () => {} };
  }
  const day = Math.floor(Date.now() / 86400000);
  let game = games[day % games.length];
  const render = () => {
    const total = game.choice_counts ? Object.values(game.choice_counts).reduce((a, b) => a + b, 0) : 0;
    const pct = i => (total ? Math.round((100 * (game.choice_counts?.[i] ?? 0)) / total) : 0);
    return `<aside class="balance" id="balance"><div class="eyebrow">Daily balance</div><h2>오늘의 밸런스 게임</h2><div class="rule">✧</div>
      <p>${esc(game.body)}</p><div class="choices">${game.options
        .map(
          o =>
            `<button type="button" data-choice="${o.index}" class="${game.my_choice === o.index ? 'royal-choice' : ''}" aria-pressed="${
              game.my_choice === o.index
            }">${esc(o.label)}${game.my_choice != null && game.choice_counts ? ` · ${pct(o.index)}%` : ''}</button>`,
        )
        .join('')}</div><small>${
        game.my_choice == null
          ? '둘 중 하나에 투표해 주세요.'
          : game.choice_counts
          ? `${total}명이 참여했어요 · 다른 쪽을 누르면 답이 바뀌어요.`
          : '참여한 사람이 10명이 넘으면 결과가 보여요 · 다른 쪽을 누르면 답이 바뀌어요.'
      }</small><p class="error"></p></aside>`;
  };
  const bind = () => {
    document.querySelectorAll('#balance [data-choice]').forEach(btn => {
      btn.onclick = () =>
        busy(btn, async () => {
          game = await api.post('/balance-games/answer', { question_id: game.id, choice: Number(btn.dataset.choice) });
          document.querySelector('#balance').outerHTML = render();
          bind();
        });
    });
  };
  return { html: render(), bind };
}

export async function homePage(app) {
  const [balance, mine] = await Promise.all([
    balanceBox(),
    api.get('/assessments/love-language/me').catch(() => []),
  ]);
  const receive = mine.find(r => r.perspective === 'RECEIVE');
  app.innerHTML = `<div class="welcome"><section class="hero"><div><div class="eyebrow">✧　Romance salon</div>
      <h1>당신의 연애는<br>어떤 이야기인가요?</h1><p>다섯 가지 사랑의 언어로 찾는 나의 로판 캐릭터</p>
      ${
        receive?.character
          ? `<a class="btn primary" href="#love-result">✧　나의 캐릭터: ${esc(receive.character_name)}</a>`
          : '<a class="btn primary" href="#love-test/RECEIVE">✧　내 성향 테스트</a>'
      }</div></section>${balance.html}</div>
    ${head('Character archive', '연애 유형 도감', '<a href="#archive">전체 유형 보기　＋</a>')}
    <div class="grid">${['M01', 'F03', 'M04', 'F05'].map(c => characterCard(c)).join('')}</div>
    ${head('Campus salon', '오늘의 살롱')}
    <div class="two"><a class="portal ballroom" href="#feed"><span>오늘의 인연을 만나 보세요</span></a>
      <a class="portal forest" href="#daily"><span>오늘의 질문은 무엇일까요?</span></a></div>`;
  balance.bind();
}

let archiveGender = 'ALL';
export function archivePage(app) {
  const codes = CHARACTER_CODES.filter(c => archiveGender === 'ALL' || CHARACTERS[c].gender === archiveGender);
  app.innerHTML = `${head('Character archive', '연애 유형 도감')}
    <p class="muted">받고 싶은 사랑의 언어 상위 두 가지와 성별로 캐릭터가 정해져요.</p>
    <div class="rail">${[
      ['ALL', '전체'],
      ['MALE', '남자 유형'],
      ['FEMALE', '여자 유형'],
    ]
      .map(([v, l]) => `<button type="button" data-g="${v}" class="${v === archiveGender ? 'active' : ''}">${l}</button>`)
      .join('')}</div>
    <div class="grid">${codes.map(c => characterCard(c)).join('')}</div><p class="muted">${esc(DISCLAIMER)}</p>`;
  app.querySelectorAll('[data-g]').forEach(b => {
    b.onclick = () => {
      archiveGender = b.dataset.g;
      archivePage(app);
    };
  });
}

export function typePage(app, code) {
  const c = CHARACTERS[code];
  if (!c) {
    archivePage(app);
    return;
  }
  const pair = (title, codes, why) =>
    `<section class="pair"><h3>${title}</h3>${codes.map(x => characterChip(x)).join('')}<p>${esc(why)}</p></section>`;
  app.innerHTML = `<div class="narrow">${head('Character archive', c.name, '<a href="#archive">유형 도감</a>')}
    <article class="box character-detail"><img src="${art(code)}" alt="${esc(c.name)}"><div class="tags">${esc(characterTags(code))}</div>
      <h3>성격</h3><p>${esc(c.personality)}</p><h3>연애할 때</h3><p>${esc(c.traits)}</p>
      ${pair('잘 맞는 캐릭터', c.good, c.goodReason)}${pair('맞춰 가면 좋은 캐릭터', c.adjust, c.adjustReason)}</article>
    <p class="muted">${esc(DISCLAIMER)}</p></div>`;
}

export async function dailyPage(app) {
  let q = null;
  try {
    q = await api.get('/daily-question');
  } catch {
    q = null;
  }
  const render = () => {
    if (!q) {
      app.innerHTML = `<div class="narrow">${head('Daily question', '오늘의 질문')}<div class="box">오늘은 준비된 질문이 없어요.</div></div>`;
      return;
    }
    const total = q.choice_counts ? Object.values(q.choice_counts).reduce((a, b) => a + b, 0) : 0;
    app.innerHTML = `<div class="narrow">${head('Daily question', '오늘의 질문')}<div class="box question">
      <small>${esc(q.publish_date)}</small><h2>${esc(q.body)}</h2><div class="answer-list">${q.options
        .map(
          o =>
            `<button type="button" data-choice="${o.index}" aria-pressed="${q.my_choice === o.index}"${
              q.my_choice != null ? ' disabled' : ''
            }>${esc(o.label)}${
              q.my_choice != null && q.choice_counts
                ? ` · ${total ? Math.round((100 * (q.choice_counts[o.index] ?? 0)) / total) : 0}%`
                : ''
            }</button>`,
        )
        .join('')}</div><p class="muted">${
        q.my_choice == null
          ? '하루에 한 번만 답할 수 있어요. 답은 다른 사람에게 보이지 않아요.'
          : q.choice_counts
          ? '다른 사람들의 선택이에요. 오늘의 질문은 한 번만 답할 수 있어요.'
          : '오늘의 질문은 한 번만 답할 수 있어요. 참여한 사람이 10명이 넘으면 비율이 보여요.'
      }</p><p class="error"></p></div></div>`;
    app.querySelectorAll('[data-choice]').forEach(btn => {
      btn.onclick = () =>
        q.my_choice == null &&
        busy(btn, async () => {
          q = await api.post('/daily-question/answer', { question_id: q.id, choice: Number(btn.dataset.choice) });
          render();
        });
    });
  };
  render();
}

export { withIeyo };
