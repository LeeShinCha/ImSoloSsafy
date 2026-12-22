// 연애테스트 6종. 바깥에서는 LOVETESTS(카드 자료), lovetestProgress(진행 상태), openLovetest(화면 열기)만 쓴다.
// 자료는 data/, 분기와 판정은 logic.js, 결과 글은 results.js. 연결 방법은 README.md 에 있다.
import { esc } from '../ui.js';
import { themeArt } from '../theme.js';
import { choose, problems, remainingText, restore, sceneAt, total, turningPoint } from './logic.js';
import { resultText, shareText } from './results.js';
import { bindScene, preload, sceneHtml } from './scene.js';
import { calendar, paw, seal, seasonTable } from './props.js';
import { download, resultCard } from './card.js';
import { WORKS } from './works.js';

export { LOVETESTS } from './works.js';

// drafts.js 와 같은 앞머리라 로그아웃·계정 전환 때 함께 지워진다. 작품마다 따로 둔다.
const keyOf = id => `solossafy.draft.lovetest.${id}`;

function read(id) {
  try {
    return JSON.parse(sessionStorage.getItem(keyOf(id)));
  } catch {
    return null;
  }
}

function write(id, value) {
  try {
    if (value) sessionStorage.setItem(keyOf(id), JSON.stringify(value));
    else sessionStorage.removeItem(keyOf(id));
  } catch {
    // 저장소가 꺼져 있어도 이 화면에서는 계속할 수 있다
  }
}

/** 카드에 붙일 진행 상태. { state: 'new' | 'doing' | 'done', label } */
export function lovetestProgress(id) {
  const work = WORKS[id];
  const { picks, step, done } = restore(work, read(id));
  if (done) return { state: 'done', label: '결과 다시 보기' };
  if (!picks.length) return { state: 'new', label: '아직 안 해 봤어요' };
  return { state: 'doing', label: `${step + 1} / ${total(work)} 이어서 하기` };
}

const reduced = matchMedia('(prefers-reduced-motion: reduce)');
const GUARD = 350; // 화면이 바뀐 직후의 두 번째 탭은 새 화면의 단추를 누르지 않은 것으로 본다

/** root 안에 테스트를 연다. onExit 는 목록으로 돌아갈 때 부른다. 없는 id 면 false. */
export function openLovetest(root, id, { onExit }) {
  const work = Object.hasOwn(WORKS, id) ? WORKS[id] : null;
  if (!work) return false;
  let state = restore(work, read(id));
  let shownAt = 0;
  let timer;
  const count = total(work);
  const save = () => write(id, state);
  const $ = sel => root.querySelector(sel);
  const early = () => performance.now() - shownAt < GUARD;
  const partner = () => (work.views ? work.views[state.view].partner : work.partner);
  const me = () => state.name.trim() || '나';

  const draw = (html, focus) => {
    clearTimeout(timer);
    root.innerHTML = `<section class="lt" data-work="${work.id}" data-kind="${work.kind}">${html}</section>`;
    shownAt = performance.now();
    $(focus)?.focus({ preventScroll: true });
    if (root.getBoundingClientRect().top < 0) root.scrollIntoView({ block: 'start' });
  };
  const on = (sel, act) => {
    const target = $(sel);
    if (target) target.onclick = () => (early() ? undefined : act());
  };

  const cover = () => {
    const begun = state.picks.length > 0;
    const views = work.views
      ? `<fieldset class="lt-views"><legend>누구의 시점으로 볼까요?</legend>${Object.entries(work.views)
          .map(([key, v]) => `<button type="button" data-view="${key}" aria-pressed="${state.view === key}"><strong>${esc(v.label)}</strong><small>${esc(v.about)}</small></button>`)
          .join('')}</fieldset>`
      : '';
    draw(
      `${sceneHtml(work.cover)}
      <div class="lt-talk"><h2 tabindex="-1">${esc(work.title)}</h2><p class="lt-teaser">${esc(work.teaser)}</p>
        ${work.hint ? `<p>${esc(work.hint)}</p>` : ''}${views}
        ${work.named ? `<label class="lt-name">이름 <input maxlength="10" placeholder="나" value="${esc(state.name)}" autocomplete="off"></label>` : ''}
        ${work.note ? `<p class="lt-note">${esc(work.note)}</p>` : ''}
        <div class="lt-actions"><button type="button" class="primary" data-go>${begun ? `${state.step + 1}번째부터 이어서` : '시작하기'}</button>
        ${begun ? '<button type="button" data-restart>처음부터</button>' : ''}<button type="button" data-exit>목록으로</button><small>${esc(work.length)}</small></div></div>`,
      'h2',
    );
    bindScene(root, work.cover);
    preload(work.scenes[state.step].art);
    const input = $('.lt-name input');
    if (input) {
      input.oninput = () => {
        state.name = input.value.slice(0, 10);
        save();
      };
      input.onkeydown = e => {
        if (e.key === 'Enter' && !e.isComposing) ask();
      };
    }
    root.querySelectorAll('[data-view]').forEach(button => {
      button.onclick = () => {
        if (state.view === button.dataset.view) return;
        state = { ...state, view: button.dataset.view, picks: [], step: 0 }; // 시점이 바뀌면 다른 이야기다
        save();
        cover();
        $(`[data-view="${state.view}"]`).focus({ preventScroll: true });
      };
    });
    on('[data-go]', ask);
    on('[data-restart]', () => {
      restart();
      ask();
    });
    on('[data-exit]', onExit);
  };

  const restart = () => {
    state = { ...state, picks: [], step: 0, done: false };
    write(id, null);
  };

  const lineHtml = ([who, text]) => {
    if (!who) return `<p class="lt-story">${esc(text)}</p>`;
    const side = who === 'me' ? 'me' : who === 'you' ? 'you' : 'other';
    const name = side === 'me' ? me() : side === 'you' ? partner() : who;
    return `<p class="lt-say ${side}"><b>${esc(name)}</b><span>${esc(text)}</span></p>`;
  };

  /** 상단 진행 표시와 장면 그림, 대사까지. 고르기와 반응 화면이 함께 쓴다. */
  const frame = (scene, filled, body) => `<div class="lt-top"><div class="lt-count"><span>${state.step + 1} / ${count}</span><strong>${remainingText(work, state.step)}</strong></div>
      <ol class="lt-lamps" aria-hidden="true">${work.scenes.map((_, i) => `<li class="${i < filled ? 'lit' : i === state.step ? 'now' : ''}"></li>`).join('')}</ol></div>
    ${body.picture}
    <div class="lt-talk" tabindex="-1" aria-label="${state.step + 1}번째 ${work.kind === 'story' ? '장면' : '질문'}">
      ${scene.season ? seasonTable(scene.season) : ''}${scene.where ? `<p class="lt-where" data-channel="${scene.channel ?? ''}">${esc(scene.where)}</p>` : ''}
      ${body.inside}</div>`;

  const ask = () => {
    save();
    const { step, picks } = state;
    const scene = sceneAt(work, step, picks, state.view);
    const picked = picks[step];
    draw(
      frame(scene, step, {
        picture: sceneHtml(scene.art, { door: step === 0 && !picked }),
        inside: `<div class="lt-lines">${scene.lines.map(lineHtml).join('')}</div><h2>${esc(scene.ask)}</h2>
          <div class="lt-options" data-kind="${work.kind}">${scene.options
            .map(o => `<button type="button" data-option="${esc(o.id)}" aria-pressed="${picked === o.id}">${esc(o.label)}</button>`)
            .join('')}</div>
          <div class="lt-actions"><button type="button" data-back>${step ? '이전으로' : '표지로'}</button>${picked ? '<button type="button" data-keep>고른 답 그대로</button>' : ''}</div>`,
      }),
      '.lt-talk',
    );
    bindScene(root, scene.art);
    preload(work.scenes[step + 1]?.art);
    root.querySelectorAll('[data-option]').forEach(button => {
      button.onclick = () => {
        if (early()) return;
        state.picks = choose(state.picks, step, button.dataset.option);
        react();
      };
    });
    on('[data-keep]', () => react());
    on('[data-back]', () => {
      if (step === 0) {
        cover();
        return;
      }
      state.step -= 1;
      ask();
    });
  };

  const react = () => {
    save();
    const { step, picks } = state;
    const scene = sceneAt(work, step, picks, state.view);
    const option = scene.options.find(o => o.id === picks[step]);
    const last = step === count - 1;
    draw(
      frame(scene, step + 1, {
        picture: sceneHtml(scene.art),
        inside: `<p class="lt-picked"><small>나의 선택</small>${esc(option.label)}</p>
          <div class="lt-reaction">${work.id === 'cat-butler' ? paw() : work.id === 'empress' ? seal() : ''}
            <p class="lt-typed" aria-hidden="true"><span></span><i></i></p><p class="lt-sr" role="status"></p></div>
          ${work.kind === 'scale' ? calendar(count, step + 1) : ''}
          <div class="lt-actions"><button type="button" data-back>다시 고르기</button><button type="button" class="primary" data-next>${last ? '결과 보기' : '다음'}</button></div>`,
      }),
      '[data-next]',
    );
    bindScene(root, scene.art);
    $('.lt-sr').textContent = option.reaction;
    // 남은 글자는 보이지 않게 미리 깔아 두어 상자 높이가 흔들리지 않게 한다
    const [shown, rest] = [$('.lt-typed span'), $('.lt-typed i')];
    const letters = Array.from(option.reaction);
    let at = 0;
    const reveal = () => {
      clearTimeout(timer);
      at = letters.length;
      shown.textContent = option.reaction;
      rest.textContent = '';
    };
    const type = () => {
      at += 1;
      shown.textContent = letters.slice(0, at).join('');
      rest.textContent = letters.slice(at).join('');
      if (at < letters.length) timer = setTimeout(type, 26);
    };
    if (reduced.matches) reveal();
    else type();
    on('.lt-reaction', reveal);
    on('[data-next]', () => {
      if (at < letters.length) {
        reveal(); // 타이핑 중 첫 탭은 글을 마저 보여 준다
        return;
      }
      if (last) {
        state.done = true;
        save();
        result();
        return;
      }
      state.step += 1;
      ask();
    });
    on('[data-back]', ask);
    $('[data-next]').scrollIntoView({ block: 'nearest' });
  };

  const noteHtml = r => `<div class="lt-flip"><div class="lt-face" data-face="front"><small>To. ${esc(me())}</small><p>${esc(r.copy)}</p><small>From. 가상의 입소 동기</small></div>
      <div class="lt-face" data-face="back" hidden><small>${esc(r.back.title)}</small><p>“${esc(r.back.text)}”</p><small>${esc(r.back.quote)}</small></div>
      <button type="button" data-flip>쪽지 뒤집기</button></div>`;

  const areaHtml = r => `<div class="lt-areas">${r.areas
      .map(a => `<div${a.top ? ' class="top"' : ''}><span>${esc(a.label)}</span><i><b style="width:${(a.point / 12) * 100}%"></b></i><span>${a.point} / 12</span></div>`)
      .join('')}</div>`;

  const triesHtml = r => `<h3>이번 주 작은 실험</h3>${
      r.tries.length > 1
        ? `<p>${esc(r.tries.map(t => t.label).join('·'))} 영역이 나란히 높았어요. 하나를 골라 읽어 보세요.</p><div class="lt-tries">${r.tries
            .map((t, i) => `<button type="button" data-try="${i}" aria-pressed="${i === 0}">${esc(t.label)}</button>`)
            .join('')}</div>`
        : `<p>${esc(r.tries[0].label)} 영역이 가장 높았어요.</p>`
    }<blockquote class="lt-word" aria-live="polite">${esc(r.tries[0].text)}</blockquote>`;

  const result = () => {
    const r = resultText(work, state.picks, state.view);
    draw(
      `<div class="lt-scroll">${sceneHtml(r.art)}
        <div class="lt-paper"><p class="lt-note">${esc(work.title)}${work.views ? ` · ${esc(work.views[state.view].label)} 시점` : ''}</p>
          <h2 tabindex="-1">${esc(r.title)}</h2>${work.id === 'cat-butler' ? `<div class="lt-stamp">${paw()}<span>집사 근무평가 완료</span></div>` : ''}
          ${r.back ? noteHtml(r) : r.areas ? '' : `<p class="lt-copy">${esc(r.copy)}</p>`}
          ${r.epilogue.map(text => `<p>${esc(text)}</p>`).join('')}
          ${r.areas ? areaHtml(r) : ''}
          <h3>내 선택이 말해 준 것</h3><ul class="lt-notes">${r.notes.map(text => `<li>${esc(text)}</li>`).join('')}</ul>
          ${r.tries?.length ? triesHtml(r) : `<h3>${r.areas ? '오늘의 한 가지' : '현실에서 써 볼 한마디'}</h3><blockquote class="lt-word">${esc(r.word)}</blockquote>`}
          ${work.note ? `<p class="lt-note">${esc(work.note)}</p>` : ''}</div></div>
      <div class="lt-actions">${work.kind === 'story' ? `<button type="button" class="primary" data-retry>다른 선택 해보기 <small>${turningPoint(r.found) + 1}장부터</small></button>` : ''}
        <button type="button" data-share>공유하기</button><button type="button" data-save>결과 그림 저장</button>
        <button type="button" data-restart>다시 하기</button><button type="button" data-exit>목록으로</button></div>
      <p class="lt-status" role="status"></p><textarea class="lt-text" readonly hidden aria-label="공유 문구"></textarea>`,
      'h2',
    );
    bindScene(root, r.art);
    const status = $('.lt-status');
    on('[data-flip]', () => {
      root.querySelectorAll('.lt-face').forEach(face => {
        face.hidden = !face.hidden;
      });
    });
    root.querySelectorAll('[data-try]').forEach(button => {
      button.onclick = () => {
        root.querySelectorAll('[data-try]').forEach(b => b.setAttribute('aria-pressed', String(b === button)));
        $('.lt-word').textContent = r.tries[button.dataset.try].text;
      };
    });
    on('[data-retry]', () => {
      const from = turningPoint(r.found);
      state = { ...state, picks: state.picks.slice(0, from), step: from, done: false };
      ask();
    });
    on('[data-share]', async () => {
      const text = shareText(work, r);
      if (navigator.share) {
        try {
          await navigator.share({ text });
          return;
        } catch (e) {
          if (e.name === 'AbortError') return; // 사용자가 공유 창을 닫았다
        }
      }
      try {
        await navigator.clipboard.writeText(text);
        status.textContent = '공유 문구를 복사했어요.';
      } catch {
        const box = $('.lt-text');
        box.value = text;
        box.hidden = false;
        box.select();
        status.textContent = '아래 문구를 복사해 주세요.';
      }
    });
    on('[data-save]', async () => {
      try {
        const image = r.art.moving ? r.art.still : r.art.src;
        download(await resultCard({ test: work.title, title: r.title, summary: r.copy, image, spare: themeArt('interior') }), `${work.title}.png`);
        status.textContent = '결과 그림을 저장했어요.';
      } catch {
        status.textContent = '그림을 만들지 못했어요. 화면을 캡처해 주세요.';
      }
    });
    on('[data-restart]', () => {
      restart();
      cover();
    });
    on('[data-exit]', onExit);
  };

  if (state.done) result();
  else cover();
  return true;
}

/** 자료 점검. 견본 화면과 테스트에서 쓴다. */
export const lovetestProblems = () => Object.fromEntries(Object.values(WORKS).map(w => [w.id, problems(w)]));
