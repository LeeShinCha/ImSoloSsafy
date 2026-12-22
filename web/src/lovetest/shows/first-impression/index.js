// 첫인상 테스트: 코르크 게시판. 종이를 오려 붙인 사진 여덟 장을 돌며 쪽지를 골라 붙이고, 가운데 접힌 쪽지를 마지막에 펼친다.
// 게시판은 3×3 칸이고 한 칸이 화면 하나다. 장면은 바깥 여덟 칸을 시계 방향으로 돌고, 카메라(.fi-world)가 옆 칸으로 옮겨 간다.
import { bindKeep, dice, font, pauseLabel, preload } from '../kit.js';
import { drawCard } from './card.js';

const RING = [[0, 0], [1, 0], [2, 0], [2, 1], [2, 2], [1, 2], [0, 2], [0, 1]];
const HOME = [1, 1];
/** 고르는 종이의 모양: 이름표, 자리표, 말풍선 쪽지, 입장권, 장보기 표, 필름, 빨래집게 수건, 방문 고리 */
const PAPER = ['tag', 'seat', 'say', 'ticket', 'list', 'film', 'cloth', 'door'];
const BITS = [7, 4, 6, 9, 3, 12, 8, 4];
const FRONT = new Set([7, 8]);
const file = (n, layer) => `assets/fi-${n}-${layer}.webp`;
const layers = n => ['bg', 'a', 'b', ...(FRONT.has(n) ? ['fg'] : [])].map(l => file(n, l));
export const RESULT = { sun: 'assets/fi-r1-a.webp', watch: 'assets/fi-r2-a.webp', humor: 'assets/fi-r3-a.webp', direct: 'assets/fi-r4-a.webp' };

/** 잡지에서 한 글자씩 오려 붙인 제목 */
const cutout = (text, esc) =>
  `<span aria-hidden="true">${text.split(' ').map((word, w) => `<span class="fi-word">${[...word].map((c, i) => {
    const n = w * 7 + i + text.length;
    return `<b class="k${Math.floor(dice(n, 3) * 7)}" style="--t:${(dice(n) * 16 - 8).toFixed(1)}deg;--n:${w * 3 + i}">${esc(c)}</b>`;
  }).join('')}</span>`).join(' ')}</span><span class="sr-only">${esc(text)}</span>`;

export default function show(game) {
  const { esc, count } = game;
  let section, world, cells, busy = false, skip = null, timers = [];
  font('fi-hand', import('../fonts/note.js'));
  font('fi-black', import('../fonts/note-black.js'));
  font('fi-serif', import('../fonts/note-serif.js'));
  font('fi-round', import('../fonts/note-round.js'));

  // ── 카메라 ─────────────────────────────────────────
  const at = ([c, r], s = 1) => `translate(${((0.5 - s * (c + 0.5)) / 3 * 100).toFixed(3)}%, ${((0.5 - s * (r + 0.5)) / 3 * 100).toFixed(3)}%) scale(${s})`;
  function fly(from, to, { zoom = 1, ms = 1150 } = {}) {
    world.style.transform = at(to, zoom);
    if (game.still() || !from) return;
    const mid = [(from[0] + to[0]) / 2, (from[1] + to[1]) / 2];
    world.animate([
      { transform: at(from, from[2] ?? 1), easing: 'cubic-bezier(.4,0,.6,1)' },
      { transform: at(mid, Math.min(0.72, zoom + 0.1)), offset: 0.46, easing: 'cubic-bezier(.3,0,.2,1)' },
      { transform: at(to, zoom) },
    ], ms);
  }

  // ── 차례대로 보여 주기. 누르면 남은 것을 한꺼번에 보여 준다 ─────
  function play(steps) {
    stop();
    if (game.still()) return steps.forEach(([, fn]) => fn());
    let next = 0;
    const run = to => { while (next < to) steps[next++][1](); if (next === steps.length) skip = null; };
    timers = steps.map(([ms], i) => game.later(() => run(i + 1), ms));
    skip = () => { stop(); run(steps.length); game.fresh(); };
  }
  function stop() {
    timers.forEach(cancel => cancel());
    timers = [];
    skip = null;
  }

  // ── 표지 ───────────────────────────────────────────
  function cover() {
    stop();
    const { work, begun, step } = game;
    section = game.mount(`
      <div class="fi-cover">
        <h1 class="fi-title">${cutout(work.title, esc)}</h1>
        <p class="fi-lead">${esc(work.lead)}</p>
        <div class="fi-peek"><img src="${file(0, 'a')}" alt="커다란 접힌 쪽지 뒤에서 고개를 내밀고 이쪽을 보는 입소 동기들"></div>
        <form class="fi-tag">
          <label for="fi-name"><small>안녕하세요!</small>제 이름은</label>
          <input id="fi-name" maxlength="10" autocomplete="off" placeholder="비워 둬도 돼요" value="${esc(game.name)}">
          <button class="fi-go">${begun ? `${step + 1}번째 쪽지부터 이어서` : '게시판 보러 가기'}</button>
        </form>
        <p class="fi-teaser">${esc(work.teaser)}</p>
        <p class="fi-small">${esc(work.length)} · ${esc(work.note)}</p>
        <p class="fi-links">${begun ? '<button type="button" data-again>처음부터 다시</button>' : ''}<button type="button" data-exit>다른 테스트 보기</button></p>
      </div>`);
    section.querySelector('form').onsubmit = e => {
      e.preventDefault();
      if (game.early()) return;
      game.setName(section.querySelector('#fi-name').value);
      preload(layers(game.step + 1));
      board();
    };
    section.querySelector('[data-again]')?.addEventListener('click', () => { game.restart(); cover(); });
    section.querySelector('[data-exit]').onclick = game.exit;
    preload(layers(step + 1));
  }

  // ── 게시판 ─────────────────────────────────────────
  function board() {
    section = game.mount(`
      <div class="fi-board">
        <div class="fi-world">
          <svg class="fi-yarn" aria-hidden="true"></svg>
          ${RING.map(([c, r], i) => `<article class="fi-cell" data-n="${i + 1}" data-paper="${PAPER[i]}" style="--c:${c};--r:${r}" inert></article>`).join('')}
          <div class="fi-cell fi-home" style="--c:1;--r:1" aria-hidden="true"><div class="fi-fold"><img src="assets/fi-fold.webp" alt=""><p>${esc(game.me)}에게</p></div></div>
        </div>
        <div class="fi-bar">
          <button type="button" class="fi-key" data-back aria-label="앞 쪽지로">‹</button>
          <div class="fi-map"><svg viewBox="0 0 200 30" aria-hidden="true"><path d="${RING.map((_, i) => `${i ? 'L' : 'M'}${12 + i * 25} ${i % 2 ? 19 : 11}`).join('')}"/>${RING.map((_, i) => `<circle cx="${12 + i * 25}" cy="${i % 2 ? 19 : 11}" r="5.5"/>`).join('')}</svg><p></p></div>
          <button type="button" class="fi-key" data-still></button>
          <button type="button" class="fi-key" data-exit aria-label="목록으로">×</button>
        </div>
        <p class="sr-only" role="status" data-say></p>
      </div>`);
    world = section.querySelector('.fi-world');
    cells = [...section.querySelectorAll('.fi-cell[data-n]')];
    cells.forEach((cell, i) => (i < game.step || game.picks[i] ? finish(i) : blank(i)));
    const pause = section.querySelector('[data-still]');
    const paint = () => { pause.textContent = game.still() ? '▶' : '❚❚'; pause.setAttribute('aria-label', pauseLabel(game)); section.classList.toggle('still', game.still()); };
    pause.onclick = () => { game.setStill(!game.still()); paint(); if (game.still()) skip?.(); };
    paint();
    section.querySelector('[data-exit]').onclick = game.exit;
    section.querySelector('[data-back]').onclick = () => {
      if (busy) return;
      const from = RING[game.step];
      if (!game.back()) return cover();
      scene(from);
    };
    section.querySelector('.fi-board').addEventListener('click', e => { if (skip && !e.target.closest('button') && !game.early()) skip(); });
    scene([...HOME, 1 / 3]);
  }

  /** 아직 가지 않은 칸 */
  function blank(i) {
    cells[i].className = 'fi-cell blank';
    cells[i].innerHTML = `<span class="fi-empty" aria-hidden="true">${i + 1}</span>`;
  }

  const photo = (i, s, after) => {
    const n = i + 1;
    return `<div class="fi-photo"><div class="fi-pic${after ? ' after' : ''}" role="img" aria-label="${esc(s.art.alt)}">
        ${layers(n).map((src, k) => `<img class="${['bg', 'a', 'b', 'fg'][k]}" src="${src}" alt="">`).join('')}
        <span class="fi-bits" aria-hidden="true">${Array.from({ length: BITS[i] }, (_, b) => `<i style="--x:${dice(b, n).toFixed(3)};--y:${dice(b, n + 9).toFixed(3)};--d:${dice(b, n + 20).toFixed(3)}"></i>`).join('')}</span>
      </div><img class="fi-pin" src="assets/fi-pin.webp" alt=""><span class="fi-where">${esc(s.where)}</span></div>
      <p class="fi-story" id="fi-s${n}">${esc(s.lines[0].text)}</p>`;
  };
  const memo = option => `<div class="fi-memo"><img class="fi-pin" src="assets/fi-pin.webp" alt=""><p class="fi-mine"><small>내가 붙인 쪽지</small>${esc(option.label)}</p><p class="fi-react">${esc(option.reaction)}</p></div>`;

  /** 이미 고른 칸 */
  function finish(i) {
    const s = game.scene(i);
    cells[i].className = 'fi-cell done';
    cells[i].innerHTML = `${photo(i, s, true)}<div class="fi-answer">${memo(s.picked)}</div>`;
  }

  function hud(i) {
    const left = count - i - 1;
    section.querySelector('.fi-map p').innerHTML = `<b>쪽지 ${i + 1}/${count}</b> ${left ? `${left}장 남았어요` : '마지막 한 장이에요'}`;
    section.querySelectorAll('.fi-map circle').forEach((dot, k) => dot.setAttribute('class', k < i ? 'on' : k === i ? 'now' : ''));
    section.querySelector('[data-back]').setAttribute('aria-label', i ? '앞 쪽지로' : '표지로');
  }

  /** 압정에서 압정까지 빨간 실. 칸 크기가 바뀌면 다시 잰다 */
  function yarn(upto) {
    const svg = section.querySelector('.fi-yarn');
    const [w, h] = [world.offsetWidth || 3, world.offsetHeight || 3];
    svg.setAttribute('viewBox', `0 0 ${w} ${h}`);
    const pin = i => [w / 3 * (RING[i][0] + 0.5), h / 3 * RING[i][1] + 62];
    svg.innerHTML = Array.from({ length: upto }, (_, i) => {
      const [[x1, y1], [x2, y2]] = [pin(i), pin(i + 1)];
      return `<path pathLength="1" class="${i === upto - 1 ? 'new' : ''}" d="M${x1} ${y1}Q${(x1 + x2) / 2 + (y2 - y1) * 0.08} ${(y1 + y2) / 2 + Math.abs(x2 - x1) * 0.09} ${x2} ${y2}"/>`;
    }).join('');
  }

  function scene(from) {
    const i = game.step;
    const n = i + 1;
    const s = game.scene();
    const cell = cells[i];
    const place = [...RING[i]];
    busy = false;
    for (let k = 0; k < count; k += 1) { if (k > i && !game.picks[k]) blank(k); cells[k].inert = k !== i; }
    cell.className = 'fi-cell now';
    cell.innerHTML = `${photo(i, s)}
      <div class="fi-answer"><div class="fi-q">
        <h2 id="fi-q${n}" tabindex="-1" aria-describedby="fi-s${n}">${esc(s.ask)}${s.picked ? ` <small>지난번엔 ‘${esc(s.picked.label)}’</small>` : ''}</h2>
        <div class="fi-opts" role="group" aria-labelledby="fi-q${n}">${s.options.map((o, k) => `<button type="button" data-option="${o.id}" style="--k:${k}"${s.picked?.id === o.id ? ' aria-pressed="true"' : ''}><span>${esc(o.label)}</span></button>`).join('')}</div>
      </div></div>${n === 6 ? '<span class="fi-timer" aria-hidden="true">7</span>' : ''}`;
    cell.querySelectorAll('[data-option]').forEach(b => { b.onclick = () => choose(b); });
    hud(i);
    yarn(i);
    fly(from, place);
    if (i + 1 < count) preload(layers(n + 1));
    const wait = game.still() ? 0 : from ? 950 : 200;
    play([
      [wait, () => cell.classList.add('look')],
      [wait + 700, () => cell.classList.add('tell')],
      [wait + 700 + 26 * s.lines[0].text.length + 700, () => {
        squeeze(cell, 'ask');
        game.fresh();
        if (n === 6) countdown(cell);
        cell.querySelector('h2').focus({ preventScroll: true });
      }],
    ]);
  }

  /** 종이가 들어올 자리만큼 사진이 줄거나 늘어난다 */
  function squeeze(cell, name) {
    const box = cell.querySelector('.fi-photo');
    const from = box.offsetHeight;
    cell.classList.add(name);
    const to = box.offsetHeight;
    if (game.still() || from === to) return;
    const size = h => ({ flexGrow: 0, flexShrink: 0, flexBasis: `${h}px` });
    box.animate([size(from), size(to)], { duration: 420, easing: 'steps(7)' });
  }

  function countdown(cell) {
    const timer = cell.querySelector('.fi-timer');
    if (game.still()) return;
    let left = 7;
    const tick = () => {
      if (!timer.isConnected || cell.classList.contains('chosen')) return;
      if (left > 1) { left -= 1; timer.textContent = left; game.later(tick, 1000); }
    };
    game.later(tick, 1000);
  }

  function choose(button) {
    if (busy || game.early()) return;
    busy = true;
    stop();
    const i = game.step;
    const cell = cells[i];
    const option = game.pick(button.dataset.option);
    for (let k = i + 1; k < count; k += 1) if (!game.picks[k]) blank(k);
    cell.classList.add('chosen');
    button.classList.add('mine');
    const last = i === count - 1;
    const paste = () => {
      cell.querySelector('.fi-answer').insertAdjacentHTML('beforeend', memo(option));
      cell.querySelector('.fi-q').remove();
      cell.querySelector('.fi-pic').classList.add('after');
      section.querySelector('[data-say]').textContent = option.reaction;
      const next = document.createElement('button');
      next.type = 'button';
      next.className = 'fi-next';
      next.textContent = last ? '가운데 쪽지 열러 가기' : '다음 쪽지';
      next.onclick = () => {
        if (game.early() || !next.isConnected) return;
        next.disabled = true;
        const done = game.next() === 'result';
        cell.className = 'fi-cell done';
        next.remove();
        if (done) finale(RING[i]);
        else scene(RING[i]);
      };
      cell.querySelector('.fi-answer').append(next);
      game.fresh();
      next.focus({ preventScroll: true });
      busy = false;
    };
    if (game.still()) paste();
    else game.later(paste, 620);
  }

  // ── 마지막: 게시판 전체가 보이고 가운데 쪽지가 열린다 ──────────
  function finale(from) {
    stop();
    cells.forEach(cell => { cell.inert = true; });
    section.querySelector('.fi-board').classList.add('end');
    section.querySelector('.fi-map p').innerHTML = `<b>쪽지 ${count}/${count}</b> 다 붙였어요`;
    section.querySelectorAll('.fi-map circle').forEach(dot => dot.setAttribute('class', 'on'));
    yarn(count - 1);
    fly(from, HOME, { zoom: 1 / 3, ms: 1500 });
    const open = () => {
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'fi-open';
      button.innerHTML = `<img src="assets/fi-fold.webp" alt=""><span>${esc(game.me)}에게 온 쪽지 펼치기</span>`;
      button.onclick = () => { if (!game.early()) result(); };
      section.querySelector('.fi-board').append(button);
      section.querySelector('[data-say]').textContent = '게시판에 접힌 쪽지 한 장이 남았어요.';
      game.fresh();
      button.focus({ preventScroll: true });
    };
    if (game.still()) open();
    else game.later(open, 1700);
  }

  // ── 결과: 펼친 쪽지 ────────────────────────────────
  function result() {
    stop();
    const r = game.result();
    const art = RESULT[r.found.key];
    section = game.mount(`
      <div class="fi-result${game.still() ? ' still' : ''}">
        <div class="fi-letter">
          <img class="fi-pin" src="assets/fi-pin.webp" alt="">
          <div class="fi-side front">
            <p class="fi-to">To. ${esc(game.me)}</p>
            <div class="fi-shot"><img src="${art}" alt="${esc(r.art.alt)}"></div>
            <h1 class="fi-title" tabindex="-1">${cutout(r.title, esc)}</h1>
            <p class="fi-copy">${esc(r.copy)}</p>
            <p class="fi-from">From. 가상의 입소 동기</p>
          </div>
          ${r.back ? `<div class="fi-side back" inert><h2>${esc(r.back.title)}</h2><p class="fi-copy">${esc(r.back.text)}</p>${r.back.quote ? `<p class="fi-quote">${esc(r.back.quote)}</p>` : ''}</div>` : ''}
        </div>
        ${r.back ? '<button type="button" class="fi-flip" aria-pressed="false">뒷면도 읽기</button>' : ''}
        <h2 class="fi-head">내 선택이 말해 준 것</h2>
        <ul class="fi-notes">${r.notes.map(t => `<li>${esc(t)}</li>`).join('')}</ul>
        <div class="fi-say"><h2>현실에서 써 볼 한마디</h2><p>${esc(r.word)}</p></div>
        <h2 class="fi-head">내가 붙인 쪽지 여덟 장</h2>
        <ol class="fi-strip">${game.picks.map((_, i) => { const s = game.scene(i); return `<li><span class="fi-thumb"><img src="${file(i + 1, 'bg')}" alt=""><img src="${file(i + 1, 'b')}" alt=""></span><small>${esc(s.where)}</small><b>${esc(s.picked.label)}</b></li>`; }).join('')}</ol>
        <div class="fi-keep">
          <button type="button" data-share>친구에게 보내기</button><button type="button" data-save>쪽지 그림으로 저장</button>
          <button type="button" data-again>처음부터 다시</button><button type="button" data-exit>다른 테스트 보기</button>
        </div>
        <p class="fi-state" role="status" data-status></p>
        <textarea data-manual hidden readonly aria-label="공유 문구"></textarea>
        <p class="fi-small">${esc(game.work.note)}</p>
      </div>`, 'h1');
    const flip = section.querySelector('.fi-flip');
    if (flip) flip.onclick = () => {
      const on = section.querySelector('.fi-letter').classList.toggle('turned');
      section.querySelector('.front').inert = on;
      section.querySelector('.back').inert = !on;
      flip.setAttribute('aria-pressed', on);
      flip.textContent = on ? '앞면 다시 보기' : '뒷면도 읽기';
    };
    section.querySelector('[data-again]').onclick = () => { game.restart(); cover(); };
    section.querySelector('[data-exit]').onclick = game.exit;
    bindKeep(game, section, () => drawCard({ title: r.title, copy: r.copy, art }));
  }

  addEventListener('resize', () => { if (section?.isConnected && world?.isConnected) yarn(section.querySelectorAll('.fi-yarn path').length); });
  if (game.done) result();
  else cover();
}
