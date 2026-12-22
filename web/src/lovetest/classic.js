// 공통 화면: 위에 장면, 아래에 질문과 선택지. shows/ 에 전용 화면이 있으면 쓰지 않는다.
import { esc } from '../ui.js';
import { backdropUrl } from './backdrop.js';
import { axisOf, choose, remainingText, restore, sceneAt, total, turningPoint } from './logic.js';
import { resultText, shareText } from './results.js';
import { reactionOf } from './motion.js';
import { bindScene, holdScene, preload, sceneHtml, stopped } from './scene.js';
import { calendar, paw, seal, seasonTable } from './props.js';
import { download, resultCard } from './card.js';
import { read, write } from './store.js';

const GUARD = 350; // 화면이 바뀐 직후의 두 번째 탭은 새 화면의 단추를 누르지 않은 것으로 본다

/** 전용 화면(shows/)이 아직 없는 테스트가 쓰는 공통 화면. */
export function openClassic(root, work, { onExit }) {
  const { id } = work;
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

  /** 장면이 먼저 움직이다가 알맞은 순간에 멈추고 질문이 나온다. 누르면 바로 질문으로 간다. */
  const ask = () => {
    save();
    const { step, picks } = state;
    const scene = sceneAt(work, step, picks, state.view);
    const picked = picks[step];
    const play = !picked && !stopped(); // 이미 답한 장면으로 돌아오면 다시 기다리지 않는다
    const length = Math.min(4600, 2000 + scene.lines.length * 800);
    draw(
      frame(scene, step, {
        picture: sceneHtml(scene.art, { door: step === 0 && play, mode: play ? 'play' : 'ask' }),
        inside: `<div class="lt-lines">${scene.lines.map(lineHtml).join('')}</div>
          ${play ? '<button type="button" class="lt-skip">눌러서 바로 질문 보기</button>' : ''}
          <div class="lt-question"${play ? ' hidden' : ''}><h2 tabindex="-1">${esc(scene.ask)}</h2>
          <div class="lt-options" data-kind="${work.kind}">${scene.options
            .map((o, i) => `<button type="button" data-option="${esc(o.id)}" aria-pressed="${picked === o.id}" style="--at:${i}">${esc(o.label)}</button>`)
            .join('')}</div>
          <div class="lt-actions"><button type="button" data-back>${step ? '이전으로' : '표지로'}</button>${picked ? '<button type="button" data-keep>고른 답 그대로</button>' : ''}</div></div>`,
      }),
      '.lt-talk',
    );
    const page = $('.lt');
    const talk = $('.lt-talk');
    const question = $('.lt-question');
    let waiting = play;
    const stop = rush => {
      if (!waiting || !page.isConnected) return;
      waiting = false;
      clearTimeout(timer);
      holdScene(figure, scene.art, rush);
      page.classList.remove('playing');
      const reading = talk.contains(document.activeElement);
      $('.lt-skip').remove();
      question.hidden = false;
      question.classList.add('come');
      shownAt = performance.now(); // 건너뛰려고 누른 손이 그 자리에 생긴 선택지를 고르지 않게 한다
      if (reading) question.querySelector('h2').focus({ preventScroll: true });
    };
    const figure = bindScene(root, scene.art, { onStop: () => stop(true) });
    if (play) {
      page.classList.add('playing');
      page.style.setProperty('--play', `${length}ms`);
      [...$('.lt-lines').children].forEach((line, i) => line.style.setProperty('--at', i));
      const skip = () => (early() ? undefined : stop(true));
      talk.onclick = skip;
      figure.onclick = skip;
      const wait = () => {
        if (document.hidden) timer = setTimeout(wait, 400); // 가려진 동안에는 질문으로 넘어가지 않는다
        else stop(false);
      };
      timer = setTimeout(wait, length);
    }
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
        picture: sceneHtml(scene.art, { mode: 'react', reaction: reactionOf(work.id, step, axisOf(option.id)) }),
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
    if (stopped()) reveal();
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
        download(await resultCard({ test: work.title, title: r.title, summary: r.copy, image, spare: backdropUrl(r.art.stage) }), `${work.title}.png`);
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
}
