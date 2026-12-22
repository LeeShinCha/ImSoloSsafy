// 광장(홈), 연애 캐릭터 도감, 캐릭터 상세, 오늘의 질문
import { themeAmbient, themeImage } from './theme.js';
import { api } from './api.js';
import { journey } from './journey.js';
import { CHARACTER_CODES, CHARACTERS, characterTags } from '../../app/src/content/characters.ts';
import { DISCLAIMER } from '../../app/src/content/loveTypes.ts';
import { art, artKey, busy, characterCard, characterPairs, characterName, characterStory, esc, head } from './ui.js';

export async function homePage(app) {
  const [mine, couple] = await Promise.all([
    api.get('/assessments/love-language/me').catch(() => []),
    journey().then(j => j.relation === 'COUPLE'),
  ]);
  const receive = mine.find(r => r.perspective === 'RECEIVE');
  app.innerHTML = `<div class="home-destination">
    <section class="hero welcome-stage">
      ${themeImage('interior', 'class="hero-art" fetchpriority="high"')}${themeAmbient()}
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
    <div class="home-ledger">
      <section class="home-roster" aria-labelledby="homeArchive">
        <div class="home-section-heading"><h2 id="homeArchive">연애 유형 도감</h2><a href="#archive">전체 유형 보기 <span aria-hidden="true">↗</span></a></div>
        <div class="roster-list">${['M01', 'F03', 'M04', 'F05'].map(code => characterCard(code)).join('')}</div>
      </section>
      <section class="home-activities" aria-labelledby="homeActivities">
        <div class="home-section-heading"><h2 id="homeActivities">오늘의 활동</h2></div>
        <div class="activity-strip">
          <a class="activity-entry" href="#camp">${themeImage('guard', 'class="guard-art" loading="lazy"')}<span>세상에 나쁜 인간은 없다<small>연애숙려캠프에서 시시비비 가리기</small></span><span class="activity-arrow" aria-hidden="true">↗</span></a>
          <a class="activity-entry" href="#daily">${themeImage('interior', 'loading="lazy"')}<span>오늘의 질문은 무엇일까요?</span><span class="activity-arrow" aria-hidden="true">↗</span></a>
          <a class="activity-entry" href="${couple ? '#feed/friends' : '#feed'}">${themeImage('exterior', 'loading="lazy"')}<span>${couple ? '새로운 친구를 만나 보세요' : '오늘의 인연을 만나 보세요'}</span><span class="activity-arrow" aria-hidden="true">↗</span></a>
        </div>
      </section>
    </div>
  </div>`;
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
