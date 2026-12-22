import { quizDraft } from './drafts.js';
import { GUEST_DRAFT, holdGuest } from './guest.js';
import { questionMotion } from './motion.js';
// 이상형 찾기(테스트 모음), 사랑의 언어 테스트·결과, 가치관 테스트·통계, 연애 사용설명서
import { api } from './api.js';
import { CHARACTERS, characterTags, withIeyo } from '../../app/src/content/characters.ts';
import { DISCLAIMER, LOVE_TYPES } from '../../app/src/content/loveTypes.ts';
import { GENDERS, VALUE_CATEGORY_FALLBACK } from '../../app/src/labels.ts';
import { art, artKey, bar, busy, characterPairs, characterName, characterStory, esc, failed, head, loading } from './ui.js';

const typeLabel = t => LOVE_TYPES[t]?.label ?? t;

export async function testHubPage(app) {
  app.innerHTML = loading();
  let love;
  let values;
  let stats;
  try {
    [love, values, stats] = await Promise.all([
      api.get('/assessments/love-language/me'),
      api.get('/assessments/values/me'),
      api.get('/stats/overview'),
    ]);
  } catch (e) {
    app.innerHTML = failed(e);
    return;
  }
  const receive = love.find(r => r.perspective === 'RECEIVE');
  const give = love.find(r => r.perspective === 'GIVE');
  const answered = values.answers.length;
  const c = receive?.character && CHARACTERS[receive.character];
  app.innerHTML = `${head('Love language', '내 성향 테스트', '<a href="#me">내 프로필</a>')}
    <div class="two">
      <section class="box">${
        receive
          ? `${c ? `<img class="thumb role-emblem" src="${art(receive.character)}" alt=""><h2>${characterName(receive.character)}</h2><p>${esc(characterTags(receive.character))} · ${characterStory(receive.character, 'personality')}</p>` : ''}
             <p>나는 ${esc(receive.primary_types.map(typeLabel).join(', '))} 유형이에요.</p>
             <div class="flex"><a class="btn primary" href="#love-result">결과 보기</a><a class="btn" href="#love-test/RECEIVE">다시 하기</a>
             <a class="btn" href="#love-test/GIVE">${give ? '표현하는 방식 다시 하기' : '표현하는 방식도 알아보기'}</a></div>`
          : `<h2>내 사랑의 언어는?</h2><p>20가지 연애 상황에서 더 마음이 가는 쪽을 골라 주세요. 매칭에 참여하려면 꼭 필요해요.</p>
             <a class="btn primary" href="#love-test/RECEIVE">테스트 시작</a>`
      }${stats.active_now?.LOVE_LANGUAGE != null ? `<p><small>지금 ${stats.active_now.LOVE_LANGUAGE}명이 하고 있어요</small></p>` : ''}</section>
      <section class="box"><h2>가치관</h2><p>괜찮은지 아닌지만 골라요. 내 답은 다른 사람에게 보이지 않고, 일치율 계산에만 써요.</p>
        ${answered ? `<p>${values.value_type_label ? `${esc(values.value_type_label)}이에요. ` : ''}${values.total}개 중 ${answered}개에 답했어요.</p>` : ''}
        <div class="flex"><a class="btn primary" href="#values">${
          answered === 0 ? '답하기' : answered < values.total ? '이어서 답하기' : '답 수정하기'
        }</a>${answered ? '<a class="btn" href="#value-stats">다른 사람들의 답 보기</a>' : ''}</div></section>
    </div>
    <div class="rail"><a class="btn" href="#archive">연애 유형 도감</a><a class="btn" href="#manual">나의 연애 사용설명서</a></div>
    ${stats.participants_total != null ? `<p class="muted">지금까지 ${stats.participants_total}명이 참여했어요.</p>` : ''}`;
}

/** 유형 테스트. 첫 문항에서 뒤로 가면 onExit, 다 풀면 onDone. guest는 로그인 전이라 답을 내지 않고 이 탭에 둔다. */
export async function runLoveTest(root, perspective, { onDone, onExit, guest = false }) {
  const draft = quizDraft(guest ? GUEST_DRAFT : 'love.'+perspective, await api.get('/assessments/love-language/questions', { auth: !guest }));
  const { questions, answers } = draft;
  let step = draft.step;
  const render = () => {
    draft.save(step);
    const q = questions[step];
    if (!q) {
      root.innerHTML = '<div class="box">문항을 준비하고 있어요.</div>';
      return;
    }
    const last = step === questions.length - 1;
    root.innerHTML = `<div class="box question ${questionMotion(root, step)}"><small>${perspective === 'GIVE' ? '표현하는 방식' : '유형 테스트'} ${step + 1} / ${questions.length}</small>
        <progress value="${step + 1}" max="${questions.length}"></progress>
        <h2>${perspective === 'GIVE' ? '어떻게 마음을 표현할까요?' : esc(q.body)}</h2>
        <div class="answer-list">${q.options
          .map(o => `<button type="button" data-choice="${o.index}" aria-pressed="${answers[q.id] === o.index}">${esc(o.label)}</button>`)
          .join('')}</div><p class="error"></p></div>
      <div class="flex test-nav"><button type="button" id="prev">뒤로가기</button><button type="button" id="next" class="primary" ${
        answers[q.id] === undefined ? 'disabled' : ''
      }>${last ? '완료' : '다음'}</button></div>`;
    root.querySelectorAll('[data-choice]').forEach(b => {
      b.onclick = () => {
        answers[q.id] = Number(b.dataset.choice);
        if (!last) step += 1;
        render();
      };
    });
    root.querySelector('#prev').onclick = () => {
      if (step === 0) {
        onExit();
        return;
      }
      step -= 1;
      render();
    };
    root.querySelector('#next').onclick = e => {
      if (!last) {
        step += 1;
        render();
        return;
      }
      if (guest) {
        holdGuest(questions.map(x => x.id), answers);
        onDone();
        return;
      }
      busy(e.currentTarget, async () => {
        await api.post('/assessments/love-language', {
          perspective,
          answers: questions.map(x => ({ question_id: x.id, choice: answers[x.id] })),
        });
        draft.clear();
        onDone();
      }, root.querySelector('.error'));
    };
  };
  render();
}

export async function loveTestPage(app, perspective = 'RECEIVE') {
  app.innerHTML = `<div class="narrow">${head('Love language test', perspective === 'GIVE' ? '표현하는 방식' : '받고 싶은 방식')}<div id="test">${loading()}</div></div>`;
  await runLoveTest(app.querySelector('#test'), perspective, {
    onDone: () => {
      location.hash = 'love-result';
    },
    onExit: () => {
      location.hash = 'test';
    },
  });
}

/** 가입한 뒤 처음 보여 주는 결과. 비교와 자세한 설명은 #love-result에 있다. */
export function loveResultCard(main, next) {
  const c = main.character && CHARACTERS[main.character];
  const types = main.primary_types.map(t => LOVE_TYPES[t]).filter(Boolean);
  return `<article class="box character-detail first-result"><div class="eyebrow">20문답 결과</div>
    ${
      c
        ? `<img class="role-emblem" src="${art(main.character)}" alt=""><div class="tags">${esc(characterTags(main.character))}</div>
      <h2 tabindex="-1">${characterName(main.character)}</h2><p>${characterStory(main.character, 'personality')}</p><h3>연애할 때</h3><p>${characterStory(main.character, 'traits')}</p>`
        : `<h2 tabindex="-1">${esc(types.map(t => t.label).join(', '))} 유형</h2>`
    }
    <h3>받고 싶은 사랑의 언어</h3>${types.map(t => `<p><strong>${esc(t.label)}</strong> · ${esc(t.summary)}</p>`).join('')}
    ${Object.entries(main.ratios)
      .map(([axis, ratio]) => [axis.toUpperCase(), ratio])
      .sort((a, b) => b[1] - a[1])
      .map(([t, ratio]) => bar(typeLabel(t), ratio, main.primary_types.includes(t)))
      .join('')}
    <p class="muted">다른 사람들과의 비교까지 담은 자세한 결과는 내 프로필의 내 성향 테스트에서 언제든 볼 수 있어요.</p>
    <button type="button" class="primary" id="resultNext">${esc(next)}</button></article>`;
}

export async function loveResultPage(app) {
  app.innerHTML = loading();
  let results;
  let stats;
  try {
    [results, stats] = await Promise.all([api.get('/assessments/love-language/me'), api.get('/stats/overview')]);
  } catch (e) {
    app.innerHTML = failed(e);
    return;
  }
  const main = results.find(r => r.perspective === 'RECEIVE');
  if (!main) {
    app.innerHTML = `<div class="narrow box"><h2>아직 결과가 없어요</h2><a class="btn primary" href="#love-test/RECEIVE">테스트 시작하기</a></div>`;
    return;
  }
  const c = main.character && CHARACTERS[main.character];
  const scores = r =>
    `<section class="box"><h3>${r.perspective === 'RECEIVE' ? '받고 싶은 방식' : '표현하는 방식'}</h3>${Object.entries(r.ratios)
      .map(([axis, ratio]) => [axis.toUpperCase(), ratio])
      .sort((a, b) => b[1] - a[1])
      .map(([t, ratio]) => bar(typeLabel(t), ratio, r.primary_types.includes(t)))
      .join('')}</section>`;
  const mine = LOVE_TYPES[main.primary_types[0]];
  const everyone = stats.love_language?.ALL;
  const genders = stats.my_type_genders;
  app.innerHTML = `<div class="narrow">${head('Love language', '테스트 결과', '<a href="#test">내 성향 테스트</a>')}
    ${
      c
        ? `<article class="box character-detail"><div class="eyebrow">나의 연애 캐릭터</div><img class="role-emblem" src="${art(main.character)}" alt="">
        <div class="tags">${esc(characterTags(main.character))}</div><h2>${characterName(main.character)}</h2><p>${characterStory(main.character, 'personality')}</p>
        <h3>연애할 때</h3><p>${characterStory(main.character, 'traits')}</p><div class="pair-row">${characterPairs('잘 맞는 캐릭터', c.good)}${characterPairs('맞춰 가면 좋은 캐릭터', c.adjust)}</div>
        ${stats.same_character_ratio != null ? `<small>나와 같은 캐릭터 조합(남·여 합산)은 ${stats.same_character_ratio}%예요.</small>` : ''}</article>`
        : ''
    }
    ${main.primary_types
      .map(t => LOVE_TYPES[t])
      .filter(Boolean)
      .map(
        info => `<section class="box"><div class="tags">${esc(info.tags.join(' '))}</div><h3>${esc(info.label)} · ${esc(info.character)}</h3>
          <p>${esc(info.summary)}</p><p>연애 스타일: ${esc(info.style)}</p><p>좋은 점: ${esc(info.strength)}</p>
          <p>살펴볼 점: ${esc(info.caution)}</p><p>이렇게 해 주면 좋아요: ${esc(info.tip)}</p></section>`,
      )
      .join('')}
    ${main.primary_types.length > 1 ? '<p class="muted">점수가 같아서 대표 유형이 두 개예요.</p>' : ''}
    ${
      mine
        ? `<section class="box"><h3>${esc(mine.label)} 유형과 잘 맞는 유형</h3><p>같은 ${esc(mine.label)} 유형끼리는 마음이 쉽게 전해져요.
          ${esc(mine.good.map(typeLabel).join(', '))} 유형과도 잘 어울려요.</p><h3>맞춰 가면 좋은 유형</h3>${mine.adjust
          .map(t => `<p>${esc(typeLabel(t))}: ${esc(LOVE_TYPES[t].tip)}</p>`)
          .join('')}</section>`
        : ''
    }
    ${results.map(scores).join('')}
    <section class="box"><h3>다른 사람들은</h3>${
      everyone
        ? `${stats.same_type_ratio != null ? `<p>나와 같은 유형은 ${stats.same_type_ratio}%예요.</p>` : ''}${Object.entries(everyone)
            .map(([t, p]) => bar(typeLabel(t), p, t === stats.my_type))
            .join('')}${
            genders ? `<small>같은 유형의 성별: ${GENDERS.map(([code, label]) => `${label} ${genders[code] ?? 0}%`).join(' · ')}</small>` : ''
          }`
        : `<p>${stats.min_sample}명 이상 참여하면 분포를 보여 드려요.</p>`
    }</section>
    <section class="box"><h3>다른 유형도 알아두기</h3>${Object.entries(LOVE_TYPES)
      .filter(([t]) => !main.primary_types.includes(t))
      .map(([, info]) => `<p>${esc(info.label)}: ${esc(info.tip)}</p>`)
      .join('')}</section>
    <div class="flex"><a class="btn" href="#love-test/RECEIVE">다시 하기</a><a class="btn" href="#love-test/GIVE">표현하는 방식</a><a class="btn" href="#archive">연애 유형 도감</a></div>
    <p class="muted">${esc(DISCLAIMER)}</p></div>`;
}

export async function valuesPage(app) {
  app.innerHTML = loading();
  let questions;
  let mine;
  try {
    [questions, mine] = await Promise.all([api.get('/assessments/values/questions'), api.get('/assessments/values/me')]);
  } catch (e) {
    app.innerHTML = failed(e);
    return;
  }
  const answers = Object.fromEntries(mine.answers.map(a => [a.question_id, a.is_ok]));
  const groups = new Map();
  for (const q of questions) {
    const key = q.category_label ?? VALUE_CATEGORY_FALLBACK;
    groups.set(key, [...(groups.get(key) ?? []), q]);
  }
  const row = q =>
    `<div class="value-q"><span>${esc(q.body)}</span><div class="chips" data-q="${q.id}">${[
      [true, '괜찮다'],
      [false, '안 괜찮다'],
    ]
      .map(([v, l]) => `<button type="button" data-v="${v}" aria-pressed="${answers[q.id] === v}">${l}</button>`)
      .join('')}</div></div>`;
  app.innerHTML = `<div class="narrow">${head('Values', '가치관 테스트', '<a href="#test">내 성향 테스트</a>')}
    <p class="muted">괜찮은지 아닌지만 골라요. 중간에 저장하고 나중에 이어서 할 수 있어요. 내 답은 다른 사람에게 보이지 않아요.</p>
    ${[...groups].map(([cat, qs]) => `<section class="box"><h3>${esc(cat)}</h3>${qs.map(row).join('')}</section>`).join('')}
    <div class="box"><p id="count"></p><button type="button" id="save" class="primary">저장</button><p class="error"></p><p id="result"></p></div></div>`;
  const count = () => {
    app.querySelector('#count').textContent = `${questions.length}개 중 ${Object.keys(answers).length}개에 답했어요.`;
  };
  count();
  app.querySelectorAll('[data-q] button').forEach(b => {
    b.onclick = () => {
      const qid = b.parentElement.dataset.q;
      answers[qid] = b.dataset.v === 'true';
      b.parentElement.querySelectorAll('button').forEach(x => x.setAttribute('aria-pressed', String(x === b)));
      count();
    };
  });
  app.querySelector('#save').onclick = e =>
    busy(e.currentTarget, async () => {
      const r = await api.post('/assessments/values', {
        answers: Object.entries(answers).map(([id, ok]) => ({ question_id: Number(id), is_ok: ok })),
      });
      app.querySelector('#result').innerHTML = `<strong>${
        r.value_type_label ? esc(withIeyo(r.value_type_label)) : '답을 저장했어요'
      }</strong> · 같은 문항에 10개 이상 답한 사람끼리 일치율이 보여요.`;
    });
}

export async function valueStatsPage(app) {
  app.innerHTML = loading();
  let questions;
  let stats;
  try {
    [questions, stats] = await Promise.all([api.get('/assessments/values/questions'), api.get('/stats/values')]);
  } catch (e) {
    app.innerHTML = failed(e);
    return;
  }
  const byId = Object.fromEntries(stats.map(s => [s.question_id, s]));
  app.innerHTML = `<div class="narrow">${head('Values', '다른 사람들의 답', '<a href="#test">내 성향 테스트</a>')}
    <p class="muted">‘괜찮다’를 고른 비율이에요. 답한 사람이 적은 문항은 숨겨요. 1시간마다 새로 세요.</p>
    <div class="box">${questions
      .map(q => {
        const s = byId[q.id];
        return `<div class="value-q"><span>${esc(q.body)}</span><span>${
          s && !s.hidden ? `${Math.round(s.ok_rate * 100)}%가 괜찮다` : '<small>아직 적어요</small>'
        }</span></div>`;
      })
      .join('')}</div></div>`;
}

export async function manualPage(app) {
  app.innerHTML = loading();
  let manual;
  try {
    manual = await api.get('/me/manual');
  } catch (e) {
    app.innerHTML = failed(e);
    return;
  }
  app.innerHTML = `<div class="narrow">${head('My manual', '나의 연애 사용설명서', '<a href="#test">내 성향 테스트</a>')}${
    manual.sections.length
      ? manual.sections.map(s => `<section class="box"><h3>${esc(s.title)}</h3><p class="written">${esc(s.body)}</p></section>`).join('')
      : `<div class="box"><p>사랑의 언어와 가치관 테스트를 마치면 사용설명서가 만들어져요.</p><a class="btn primary" href="#test">테스트하러 가기</a></div>`
  }<p class="muted">미리 만들어 검수한 문장으로 꾸몄어요. 참고용이에요.</p></div>`;
}
