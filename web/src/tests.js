import { quizDraft } from './drafts.js';
import { GUEST_DRAFT, holdGuest } from './guest.js';
import { questionMotion } from './motion.js';
// 이상형 찾기(테스트 모음), 사랑의 언어 테스트·결과, 가치관 테스트·통계, 연애 사용설명서
import { api } from './api.js';
import { CHARACTERS, characterTags } from '../../app/src/content/characters.ts';
import { DISCLAIMER, LOVE_TYPES } from '../../app/src/content/loveTypes.ts';
import { GENDERS, VALUE_CATEGORY_FALLBACK } from '../../app/src/labels.ts';
import { art, artKey, bar, busy, characterPairs, characterName, characterStory, esc, failed, head, loading, returnFromEditor } from './ui.js';

const typeLabel = t => LOVE_TYPES[t]?.label ?? t;

export async function testHubPage(app) {
  app.innerHTML = loading();
  let love;
  let stats;
  try {
    [love, stats] = await Promise.all([
      api.get('/assessments/love-language/me'),
      api.get('/stats/overview'),
    ]);
  } catch (e) {
    app.innerHTML = failed(e);
    return;
  }
  const receive = love.find(r => r.perspective === 'RECEIVE');
  const give = love.find(r => r.perspective === 'GIVE');
  const c = receive?.character && CHARACTERS[receive.character];
  app.innerHTML = `<div class="narrow">${head('Love language', '내 성향 테스트', '<a href="#me">마이페이지</a>')}
    <section class="box">${
        receive
          ? `${c ? `<img class="thumb role-emblem" src="${art(receive.character)}" alt=""><h2>${characterName(receive.character)}</h2><p>${esc(characterTags(receive.character))} · ${characterStory(receive.character, 'personality')}</p>` : ''}
             <p>나는 ${esc(receive.primary_types.map(typeLabel).join(', '))} 유형이에요.</p>
             <div class="flex"><a class="btn primary" href="#love-result">결과 보기</a><a class="btn" href="#love-test/RECEIVE">다시 하기</a>
             <a class="btn" href="#love-test/GIVE">${give ? '표현하는 방식 다시 하기' : '표현하는 방식도 알아보기'}</a></div>`
          : `<h2>내 사랑의 언어는?</h2><p>20문답으로 나의 연애 유형을 알아봐요.</p>
             <a class="btn primary" href="#love-test/RECEIVE">테스트 시작</a>`
      }${stats.active_now?.LOVE_LANGUAGE != null ? `<p><small>지금 ${stats.active_now.LOVE_LANGUAGE}명이 하고 있어요</small></p>` : ''}</section>
    <div class="rail"><a class="btn" href="#archive">연애 유형 도감</a></div>
    ${stats.participants_total != null ? `<p class="muted">지금까지 ${stats.participants_total}명이 참여했어요.</p>` : ''}</div>`;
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
        if (last) {
          render();
          return;
        }
        // 넘어가기 전에 선택을 보여 주고 연속 입력으로 다음 답까지 눌리는 것을 막는다.
        draft.save(step);
        root.querySelectorAll('button').forEach(button => {
          button.disabled = true;
          if (button.hasAttribute('data-choice')) button.setAttribute('aria-pressed', String(button === b));
        });
        setTimeout(() => {
          if (!b.isConnected) return;
          step += 1;
          render();
        }, 180);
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
export function loveResultCard(main, solo) {
  const c = main.character && CHARACTERS[main.character];
  const types = main.primary_types.map(t => LOVE_TYPES[t]).filter(Boolean);
  return `<article class="box character-detail first-result"><div class="eyebrow">20문답 결과</div>
    ${
      c
        ? `<img class="role-emblem" src="${art(main.character)}" alt=""><div class="tags">${esc(characterTags(main.character))}</div>
      <h2 tabindex="-1">${characterName(main.character)}</h2><p>${characterStory(main.character, 'personality')}</p>`
        : `<h2 tabindex="-1">${esc(types.map(t => t.label).join(', '))} 유형</h2>`
    }
    <details class="result-details"><summary>사랑의 언어 · ${esc(types.map(t => t.label).join(' · '))}</summary>
    ${c ? `<p>${characterStory(main.character, 'traits')}</p>` : ''}
    ${types.map(t => `<p><strong>${esc(t.label)}</strong> · ${esc(t.summary)}</p>`).join('')}
    ${Object.entries(main.ratios)
      .map(([axis, ratio]) => [axis.toUpperCase(), ratio])
      .sort((a, b) => b[1] - a[1])
      .map(([t, ratio]) => bar(typeLabel(t), ratio, main.primary_types.includes(t)))
      .join('')}
    </details>
    <div class="result-actions">
      ${solo ? '<button type="button" class="primary" id="addProfile">프로필 추가하기</button>' : ''}
      <button type="button" class="${solo ? '' : 'primary'}" id="resultNext">메인으로 가기</button>
    </div></article>`;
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

export async function valuesPage(app, fromJoin = false) {
  app.innerHTML = loading();
  const [questions, mine, limits] = await Promise.all([
    api.get('/assessments/values/questions'), api.get('/assessments/values/me'), api.get('/me/dealbreakers'),
  ]);
  if (!app.isConnected) return;
  const active = new Set(questions.map(q => q.id));
  const answers = new Map(mine.answers.filter(a => active.has(a.question_id)).map(a => [a.question_id, a.is_ok]));
  const fixed = new Set(limits.question_ids.filter(id => answers.has(id)));
  const max = limits.max_count;
  const groups = new Map();
  for (const q of questions) {
    const key = q.category_label ?? VALUE_CATEGORY_FALLBACK;
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(q);
  }
  const row = q => `<div class="value-q" role="group" aria-labelledby="value-${q.id}" data-q="${q.id}">
    <span id="value-${q.id}">${esc(q.body)}</span>
    <div class="value-actions">
      <div class="chips">${[[true, '괜찮다'], [false, '안 괜찮다']].map(([v, l]) =>
        `<button type="button" data-v="${v}" aria-pressed="${answers.get(q.id) === v}">${l}</button>`
      ).join('')}</div>
      <label class="fixed-value"><input type="checkbox" ${fixed.has(q.id) ? 'checked' : ''}>양보 불가</label>
    </div>
  </div>`;
  app.innerHTML = `<div class="narrow values-page">${head('Values', '가치관 테스트', fromJoin ? '<a class="editor-back" href="#join">‹ 매칭 참여</a>' : '<a href="#me">마이페이지</a>')}
    <div class="flex"><a href="#value-stats">다른 사람들의 답 보기</a><small id="valueType">${esc(mine.value_type_label ?? '')}</small></div>
    <p class="muted">답한 문항 중 최대 ${max}개까지 양보 불가로 표시할 수 있어요. 답이 다르면 서로 추천되지 않아요.</p>
    <div class="value-list">${[...groups].map(([cat, qs]) =>
      `<section class="box"><h3>${esc(cat)}</h3>${qs.map(row).join('')}</section>`).join('')}</div>
    <div class="box values-save">
      <div><strong id="count" role="status"></strong><p class="error" role="alert"></p><p id="result" role="status"></p></div>
      <button type="button" id="save" class="primary">저장</button>
    </div></div>`;
  const list = app.querySelector('.value-list');
  const checks = [...list.querySelectorAll('input')];
  const save = app.querySelector('#save');
  const error = app.querySelector('.error');
  const result = app.querySelector('#result');
  const update = () => {
    app.querySelector('#count').textContent = `답변 ${answers.size}/${questions.length} · 양보 불가 ${fixed.size}/${max}`;
    save.disabled = !answers.size;
    result.textContent = error.textContent = '';
    for (const check of checks) {
      const id = Number(check.closest('[data-q]').dataset.q);
      check.disabled = !answers.has(id) || (!check.checked && fixed.size >= max);
    }
  };
  list.onclick = e => {
    const button = e.target.closest('[data-v]');
    if (!button) return;
    const row = button.closest('[data-q]');
    answers.set(Number(row.dataset.q), button.dataset.v === 'true');
    row.querySelectorAll('[data-v]').forEach(b => b.setAttribute('aria-pressed', String(b === button)));
    update();
  };
  list.onchange = e => {
    const id = Number(e.target.closest('[data-q]').dataset.q);
    if (e.target.checked) fixed.add(id);
    else fixed.delete(id);
    update();
  };
  update();
  save.onclick = () => busy(save, async () => {
    list.inert = true;
    result.textContent = '';
    try {
      const r = await api.post('/assessments/values', {
        answers: [...answers].map(([question_id, is_ok]) => ({ question_id, is_ok })),
      });
      try {
        await api.put('/me/dealbreakers', { question_ids: [...fixed] });
      } catch (err) {
        error.textContent = '답변만 저장됐어요. 양보 불가 항목을 다시 저장해 주세요.';
        return;
      }
      app.querySelector('#valueType').textContent = r.value_type_label ?? '';
      if (fromJoin && answers.size === questions.length && app.isConnected) {
        returnFromEditor(true);
        return;
      }
      if (fromJoin) {
        result.textContent = `저장 완료 · ${questions.length - answers.size}문항 남았어요.`;
        return;
      }
      result.textContent = r.value_type_label ? `저장 완료 · ${r.value_type_label}` : '저장했어요.';
    } finally {
      list.inert = false;
    }
  }, error);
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
  app.innerHTML = `<div class="narrow">${head('Values', '다른 사람들의 답', '<a href="#values">가치관 테스트</a>')}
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
  app.innerHTML = `<div class="narrow">${head('My manual', '나의 연애 사용설명서', '<a href="#me">마이페이지</a>')}${
    manual.sections.length
      ? manual.sections.map(s => `<section class="box"><h3>${esc(s.title)}</h3><p class="written">${esc(s.body)}</p></section>`).join('')
      : `<div class="box"><p>사랑의 언어와 가치관 테스트를 마치면 사용설명서가 만들어져요.</p><a class="btn primary" href="#test">내 성향 테스트</a> <a class="btn" href="#values">가치관 테스트</a></div>`
  }<p class="muted">미리 만들어 검수한 문장으로 꾸몄어요. 참고용이에요.</p></div>`;
}
