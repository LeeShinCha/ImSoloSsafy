// 재혼황후 시뮬레이션: 로판 표지 같은 인물 컷이 화면을 채우는 비주얼 노벨. 소품 그림이 먼저 나오고 화면을 누르면 말이 이어진다.
// 선택지는 밀랍으로 봉한 편지 세 통이고, 봉인을 뜯으면 답이 돌아온다. 장이 바뀔 때마다 검은 막이 닫혔다 열린다.
import { bindKeep, dice, font, pauseLabel, preload, sequence } from '../kit.js';
import { drawCard } from './card.js';
import { ALT, CAST, FOCUS, FROM, SETS, STRIPS } from './sets.js';

const url = name => `assets/em-${name}.webp`;
const NUMBERS = ['첫', '두', '세', '네', '다섯', '여섯', '일곱', '여덟', '아홉', '마지막'];

export default function show(game) {
  const { esc, count } = game;
  const beats = sequence(game);
  let section, stage;
  /** 장면 안의 쪽: 0 = 그림만, 1~n = 말, n+1 = 물음 */
  let at = 0;
  let typing = null;
  let busy = false;
  font('em-song', import('../fonts/song-myung.js'));
  font('em-gowun', import('../fonts/gowun-batang.js'));

  // ── 그림 ───────────────────────────────────────────
  const bits = (kind, n = 16) => `<span class="em-air ${kind}" aria-hidden="true">${Array.from({ length: n }, (_, k) => `<i style="--x:${(dice(k, 4) * 100).toFixed(1)}%;--y:${(dice(k, 8) * 100).toFixed(1)}%;--d:${dice(k, 12).toFixed(2)};--z:${(0.5 + dice(k, 16)).toFixed(2)}"></i>`).join('')}</span>`;
  function set(key) {
    const { near, lights = [], stars = [], layer } = SETS[key];
    // 다가간 자리가 화면 가운데로 오되 그림 밖이 드러나지 않게 한다
    let zoom = '';
    if (near) {
      const [x, y, z] = near;
      const fit = (p, to) => Math.min(p * z, Math.max(100 - (100 - p) * z, to)) - p;
      zoom = `--cy:${y / 100};--nx:${fit(x, 50).toFixed(1)}%;--ny:${fit(y, 42).toFixed(1)}%;--nz:${z};transform-origin:${x}% ${y}%`;
    }
    return `<div class="em-set" data-set="${key}" style="${zoom}">
        <img class="em-bg" src="${url(key)}" alt="${esc(ALT[key])}">
        ${layer ? `<img class="em-layer ${layer[0]}" src="${url(`l-${layer[0]}`)}" alt="" style="left:${layer[1]}%;top:${layer[2]}%;width:${layer[3]}%">` : ''}
        ${lights.map(([x, y, d], i) => `<b class="em-light" style="left:${x}%;top:${y}%;width:${d}%;--d:${(i * 0.37 % 1).toFixed(2)}"></b>`).join('')}
        ${stars.map(([x, y], i) => `<b class="em-star" style="left:${x}%;top:${y}%;--d:${(i * 0.31 % 1).toFixed(2)}"></b>`).join('')}
      </div>`;
  }
  const wax = k => `<span class="em-wax" aria-hidden="true"><img src="${url(`wax-${k}`)}" alt=""><img src="${url(`wax-${k}`)}" alt=""></span>`;
  const quotes = text => esc(text).replace(/“[^”]*”/g, q => `<q>${q}</q>`);
  /** 보석이 하나씩 켜지는 왕관 */
  function tiara(lit, now) {
    const tip = i => [12 + i * 19.6, 34 - 24 * Math.sin(Math.PI * (i + 0.5) / count)];
    const path = Array.from({ length: count }, (_, i) => { const [x, y] = tip(i); return `L${x},${y.toFixed(1)}${i < count - 1 ? ` L${(x + 9.8).toFixed(1)},${(y / 2 + tip(i + 1)[1] / 2 + 13).toFixed(1)}` : ''}`; }).join(' ');
    return `<svg viewBox="0 0 200 60" aria-hidden="true"><path fill="#f3d98b" fill-opacity=".18" stroke="#f0d184" stroke-width="1.6" stroke-linejoin="round" d="M4,50 ${path} L196,50 C140,59 60,59 4,50Z"/>${Array.from({ length: count }, (_, i) => { const [x, y] = tip(i); return `<circle ${i === now ? 'class="now" ' : ''}fill="${i < lit ? ['#ff5d7d', '#6cc7ff', '#6be0a8'][i % 3] : i === now ? '#fff6d4' : '#1b2350'}" stroke="#f0d184" stroke-width="1.2" cx="${x.toFixed(1)}" cy="${(y - 4).toFixed(1)}" r="${i === now ? 5.6 : 4.6}"/>`; }).join('')}</svg>`;
  }

  // ── 표지 ───────────────────────────────────────────
  function cover() {
    beats.stop();
    const { work, begun, step } = game;
    const [first, ...rest] = work.title.split(' ');
    section = game.mount(`
      <div class="em-stage em-cover">
        ${set(0)}
        ${bits(SETS[0].air)}
        <div class="em-shade"></div>
        <div class="em-front">
          <h1 class="em-title"><span>${esc(first)}</span><small>${esc(rest.join(' '))}</small></h1>
          <p class="em-lead">${esc(work.lead)}</p>
          <p class="em-teaser">${esc(work.teaser)}</p>
          <button type="button" class="em-open" data-start>${wax(1)}<span>${begun ? `${step + 1}장부터 이어서 읽기` : '봉인을 뜯고 시작하기'}</span></button>
          <p class="em-small">${esc(work.length)}</p>
          <p class="em-links">${begun ? '<button type="button" data-again>처음부터 다시</button>' : ''}<button type="button" data-exit>다른 테스트 보기</button></p>
        </div>
      </div>`);
    const open = section.querySelector('[data-start]');
    open.onclick = () => {
      if (busy || game.early()) return;
      busy = true;
      open.classList.add('broken');
      const go = () => { busy = false; palace(); scene(); };
      if (game.still()) go();
      else game.later(go, 620);
    };
    section.querySelector('[data-again]')?.addEventListener('click', () => { game.restart(); cover(); });
    section.querySelector('[data-exit]').onclick = game.exit;
    ready(step);
  }
  const cut = name => url(`c-${name}`);
  function ready(i) {
    const { layer } = SETS[i + 1];
    preload([url(i + 1), ...(layer ? [url(`l-${layer[0]}`)] : []), ...Object.values(CAST[i].line ?? {}).slice(0, 1).map(cut), cut(CAST[i].ask), url('wax-1'), url('wax-2'), url('wax-3')]);
  }

  // ── 무대 ───────────────────────────────────────────
  function palace() {
    section = game.mount(`
      <div class="em-stage">
        <div class="em-view"></div>
        <div class="em-cast"></div>
        <div class="em-dust"></div>
        <div class="em-shade"></div>
        <header class="em-bar">
          <button type="button" class="em-key" data-back>‹</button>
          <button type="button" class="em-key" data-log aria-expanded="false">기록</button>
          <p class="em-count"></p>
          <button type="button" class="em-key" data-still></button>
          <button type="button" class="em-key" data-exit aria-label="목록으로">×</button>
        </header>
        <div class="em-foot"></div>
        <p class="sr-only" aria-live="polite" data-say></p>
        <div class="em-log" hidden></div>
        <div class="em-curtain" aria-hidden="true"><i></i><p></p><i></i></div>
      </div>`);
    stage = section.querySelector('.em-stage');
    const pause = section.querySelector('[data-still]');
    const paint = () => { pause.textContent = game.still() ? '▶' : '❚❚'; pause.setAttribute('aria-label', pauseLabel(game)); stage.classList.toggle('still', game.still()); };
    pause.onclick = () => { game.setStill(!game.still()); paint(); if (!game.still()) return; finish(); beats.stop(); if (at === 0) { at = 1; draw(); } };
    paint();
    section.querySelector('[data-exit]').onclick = game.exit;
    section.querySelector('[data-back]').onclick = back;
    const log = section.querySelector('.em-log');
    const key = section.querySelector('[data-log]');
    key.onclick = () => {
      log.hidden = !log.hidden;
      key.setAttribute('aria-expanded', !log.hidden);
      if (log.hidden) return;
      log.innerHTML = history();
      log.scrollTop = log.scrollHeight;
      log.querySelector('button').onclick = () => { key.click(); key.focus(); };
      log.querySelector('button').focus({ preventScroll: true });
    };
    stage.addEventListener('click', e => { if (!e.target.closest('button, .em-log') && !game.early()) advance(); });
  }

  /** 지난 대사: 지금 장면에서 나온 말과 앞 장에서 고른 답 */
  function history() {
    const s = game.scene();
    const before = Array.from({ length: game.step }, (_, i) => game.scene(i)).filter(p => p.picked);
    return `<h2>지난 기록</h2>${before.map(p => `<section><h3>${esc(p.where)}</h3><p class="mine">${esc(p.picked.label)}</p><p>${esc(p.picked.reaction)}</p></section>`).join('')}<section><h3>${esc(s.where)}</h3>${s.lines.slice(0, at).map(l => `<p>${l.side === 'story' ? '' : `<b>${esc(l.name)}</b> `}${esc(l.text)}</p>`).join('') || '<p>아직 아무 말도 나오지 않았다.</p>'}</section><button type="button" class="em-btn">닫기</button>`;
  }

  function back() {
    if (busy) return;
    typing?.stop();
    beats.stop();
    if (stage.classList.contains('told')) return draw();
    if (at > 1) { at -= 1; return draw(); }
    if (!game.back()) cover();
    else { scene(false); }
  }

  /** 막이 닫히고 다음 장의 이름이 뜬 뒤 열린다 */
  function curtain(title, swap) {
    const el = section.querySelector('.em-curtain');
    el.querySelector('p').innerHTML = title;
    if (game.still()) return swap();
    busy = true;
    el.className = 'em-curtain shut';
    game.later(() => {
      swap();
      game.later(() => { el.className = 'em-curtain part'; busy = false; game.later(() => { if (el.classList.contains('part')) el.className = 'em-curtain'; }, 800); }, 1150);
    }, 560);
  }

  function scene(forward = true) {
    const i = game.step;
    const s = game.scene();
    const [land, place = ''] = s.where.split(' · ');
    curtain(`<b>${NUMBERS[i]} ${i === count - 1 ? '장' : '번째 장'}</b><span>${esc(place || land)}</span><small>${place ? esc(land) : ''}</small>`, () => {
      section.querySelector('.em-view').innerHTML = set(i + 1);
      section.querySelector('.em-dust').innerHTML = bits(SETS[i + 1].air);
      const left = count - i - 1;
      section.querySelector('.em-count').innerHTML = `${tiara(i, i)}<span><b>${i + 1}</b> / ${count}장${left ? `, ${left}장 남음` : ', 마지막 장'}</span>`;
      section.querySelector('[data-back]').setAttribute('aria-label', '뒤로');
      // 처음 볼 때는 그림부터, 움직임을 멈췄거나 되돌아왔으면 첫 마디부터
      at = forward && !game.still() ? 0 : 1;
      draw();
      if (at === 0) beats.play([[2900, advance]]);
      ready(Math.min(count - 1, i + 1));
      preload([...new Set([...Object.values(CAST[i].tell), ...(back4(i) ? [CAST[i].echo[back4(i)], CAST[i].extra?.[back4(i)]] : [])])].filter(Boolean).map(cut));
    });
  }

  // ── 말 ────────────────────────────────────────────
  const back4 = i => FROM[i] !== undefined && game.scene(FROM[i]).picked?.axis;
  /** 인물 컷을 바꾼다. 이름이 비면 무대 그림만 남는다 */
  function cast(name) {
    const box = section.querySelector('.em-cast');
    const old = box.querySelector('.em-cut:not(.out)');
    if ((old?.dataset.cut ?? '') === name) return;
    if (old) {
      if (game.still()) old.remove();
      else { old.classList.add('out'); game.later(() => old.remove(), 520); }
    }
    if (name) box.insertAdjacentHTML('beforeend', `<div class="em-cut${STRIPS.includes(name) ? ' strip' : ''}" data-cut="${name}" style="--f:${(FOCUS[name] ?? 50) / 100}"><span><img src="${cut(name)}" alt=""></span></div>`);
  }

  /** 한 글자씩 적는다. 자리는 처음부터 다 잡아 두어 글이 밀리지 않는다 */
  function write(el, text, before = '') {
    typing?.stop();
    section.querySelector('[data-say]').textContent = before + text;
    const done = () => { typing = null; el.innerHTML = quotes(text); el.closest('.em-box').classList.add('full'); };
    if (game.still()) return done();
    let n = 0;
    let cancel;
    const tick = () => {
      n += 1;
      el.innerHTML = `${esc(text.slice(0, n))}<s>${esc(text.slice(n))}</s>`;
      if (n >= text.length) return done();
      cancel = game.later(tick, /[.,?!…]/.test(text[n - 1]) ? 170 : 34);
    };
    typing = { stop() { cancel?.(); typing = null; }, finish() { cancel?.(); done(); } };
    tick();
  }
  const finish = () => typing?.finish();

  function box(kind, name, extra = '') {
    section.querySelector('.em-foot').innerHTML = `<div class="em-box ${kind}">${name ? `<p class="em-name">${esc(name)}</p>` : ''}${kind === 'note' ? wax(2) : ''}<p class="em-text" aria-hidden="true"></p>${extra}</div>`;
    return section.querySelector('.em-text');
  }

  function draw() {
    const i = game.step;
    const s = game.scene();
    const line = s.lines[at - 1];
    typing?.stop();
    stage.classList.toggle('near', at === 0);
    stage.classList.toggle('asking', at > s.lines.length);
    stage.classList.remove('told');
    if (at === 0) {
      cast('');
      section.querySelector('.em-foot').innerHTML = '<button type="button" class="em-hint">화면을 누르면 이야기가 이어져요</button>';
      section.querySelector('.em-hint').onclick = () => { if (!game.early()) advance(); };
      return;
    }
    if (!line) return ask();
    const letter = /편지|답장/.test(line.name ?? '');
    const kind = line.side === 'story' ? 'mind' : letter ? 'note' : 'say';
    const tail = letter ? '' : line.side === 'story' ? (at > 1 && CAST[i].extra?.[back4(i)]) || '' : CAST[i].line?.[line.name] ?? '';
    cast(tail);
    const el = box(kind, line.side === 'story' ? '' : line.name, '<button type="button" class="em-more" aria-label="다음"></button>');
    section.querySelector('.em-more').onclick = () => { if (!game.early()) advance(); };
    write(el, line.text, `${at === 1 ? `${s.where}. ` : ''}${line.name ? `${line.name}: ` : ''}`);
    game.fresh();
    section.querySelector('.em-more').focus({ preventScroll: true });
  }

  function advance() {
    if (busy || !stage || stage.classList.contains('asking')) return;
    if (typing) return finish();
    beats.stop();
    at += 1;
    draw();
  }

  // ── 봉인된 편지 세 통 ─────────────────────────────────
  function ask() {
    const i = game.step;
    const s = game.scene();
    cast(CAST[i].ask);
    section.querySelector('.em-foot').innerHTML = `
      <h2 class="em-ask" tabindex="-1">${esc(s.ask)}</h2>
      <div class="em-letters">${s.options.map((o, k) => `<button type="button" class="em-letter${s.picked?.id === o.id ? ' before' : ''}" data-option="${o.id}" style="--k:${k}">${wax(k + 1)}<span>${esc(o.label)}</span></button>`).join('')}</div>`;
    section.querySelectorAll('.em-letter').forEach(b => { b.onclick = () => open(b); });
    game.fresh();
    section.querySelector('.em-ask').focus({ preventScroll: true });
  }

  function open(button) {
    if (busy || game.early()) return;
    busy = true;
    const i = game.step;
    const echo = back4(i);
    const option = game.pick(button.dataset.option);
    section.querySelectorAll('.em-letter').forEach(b => { b.classList.add(b === button ? 'broken' : 'burn'); b.inert = true; });
    const tell = () => {
      busy = false;
      const last = i === count - 1;
      stage.classList.remove('asking');
      stage.classList.add('told');
      const tail = (echo === option.axis && CAST[i].echo?.[option.axis]) || CAST[i].tell[option.axis];
      cast(tail);
      const seal = [...button.parentNode.children].indexOf(button) + 1;
      const el = box('mind', '', `<button type="button" class="em-btn" data-next>${last ? '마지막 편지 열기' : '다음 장으로'}</button>`);
      el.closest('.em-box').insertAdjacentHTML('beforebegin', `<div class="em-mine">${wax(seal)}<p><b class="sr-only">나의 답: </b>${esc(option.label)}</p></div>`);
      const go = section.querySelector('[data-next]');
      go.onclick = () => {
        if (busy || game.early()) return;
        typing?.stop();
        if (game.next() === 'result') finale();
        else scene();
      };
      section.querySelector('.em-count').firstElementChild.outerHTML = tiara(i + 1, -1);
      write(el, option.reaction);
      game.fresh();
      go.focus({ preventScroll: true });
    };
    if (game.still()) tell();
    else game.later(tell, 900);
  }

  // ── 마지막 편지 ───────────────────────────────────────
  function finale() {
    beats.stop();
    const found = game.result().found.key;
    preload([url(`r${found}`)]);
    if (game.still()) return result();
    curtain('', () => {
      section.querySelector('.em-view').innerHTML = '<div class="em-dark"></div>';
      section.querySelector('.em-dust').innerHTML = bits('rise', 22);
      cast('');
      stage.classList.remove('told');
      stage.classList.add('end');
      section.querySelector('.em-count').innerHTML = `${tiara(count, -1)}<span>보석 열 개가 모두 켜졌다</span>`;
      section.querySelector('[data-back]').hidden = true;
      section.querySelector('[data-log]').hidden = true;
      section.querySelector('.em-foot').innerHTML = `<button type="button" class="em-last"><svg viewBox="0 0 300 200" aria-hidden="true"><path d="M0 200L122 88M300 200L178 88" fill="none" stroke="#a97c3a88"/><path d="M0 0L150 116L300 0Z" fill="#fff6dd" stroke="#a97c3a" stroke-width="1.4"/><path d="M9 3L150 111L291 3" fill="none" stroke="#d9b56a" stroke-width=".8"/></svg>${wax(3)}<span>봉인을 눌러 마지막 장을 펼치기</span></button>`;
      const seal = section.querySelector('.em-last');
      seal.onclick = () => {
        if (busy || game.early()) return;
        busy = true;
        seal.classList.add('broken');
        game.later(() => { busy = false; result(); }, 1000);
      };
      seal.focus({ preventScroll: true });
    });
  }

  // ── 결과: 금박을 입힌 실록 한 장 ─────────────────────────
  function result() {
    beats.stop();
    busy = false;
    const r = game.result();
    const art = `r${r.found.key}`;
    const [open, ...rest] = r.epilogue;
    section = game.mount(`
      <div class="em-result${game.still() ? ' still' : ''}">
        ${bits('rise', 14)}
        <div class="em-crown">${tiara(count, -1)}</div>
        <article class="em-book">
          <figure><img src="${url(art)}" alt="${esc(ALT[art])}"></figure>
          <h1 class="em-title" tabindex="-1">${esc(r.title)}</h1>
          <p class="em-copy">${esc(r.copy)}</p>
          <p class="em-tale"><span class="sr-only">${esc(open)}</span><span class="em-cap" aria-hidden="true">${esc(open[0])}</span><span aria-hidden="true">${esc(open.slice(1))}</span></p>
          ${rest.map(t => `<p class="em-tale">${esc(t)}</p>`).join('')}
          <h2>내가 봉인을 뜯은 편지들</h2>
          <ol>${game.picks.map((_, i) => { const s = game.scene(i); return `<li><small>${esc(s.where.split(' · ').pop())}</small>${esc(s.picked.label)}</li>`; }).join('')}</ol>
          <h2>기록관이 덧붙인 말</h2>
          <ul>${r.notes.map(t => `<li>${esc(t)}</li>`).join('')}</ul>
        </article>
        <aside class="em-word">${wax(1)}<h2>현실에서 써 볼 한마디</h2><p>${esc(r.word)}</p></aside>
        <div class="em-keep">
          <button type="button" class="em-btn" data-share>친구에게 보내기</button>
          <button type="button" class="em-btn alt" data-save>그림으로 저장</button>
          <button type="button" class="em-btn alt" data-retry>갈림길부터 다시</button>
          <button type="button" class="em-btn alt" data-again>처음부터 다시</button>
        </div>
        <p class="em-state" role="status" data-status></p>
        <textarea data-manual hidden readonly aria-label="공유 문구"></textarea>
        <p class="em-links"><button type="button" data-exit>다른 테스트 보기</button></p>
      </div>`, 'h1');
    section.querySelector('[data-retry]').onclick = () => { game.retry(); palace(); scene(); };
    section.querySelector('[data-again]').onclick = () => { game.restart(); cover(); };
    section.querySelector('[data-exit]').onclick = game.exit;
    bindKeep(game, section, () => drawCard({ title: r.title, copy: r.copy, art: url(art), seals: [1, 2, 3].map(k => url(`wax-${k}`)) }));
  }

  if (game.done) result();
  else cover();
}
