// 결혼 시뮬레이션: 점토로 빚은 식탁 무대. 식탁 위 물건을 눌러 답하고, 고른 물건은 선반에 모였다가 마지막에 식탁으로 돌아온다.
// 무대 그림은 투명 바탕의 정사각형이고, 물건 자리와 둘째 컷(깜박임)의 위치는 그림을 뽑을 때 함께 나온 stage.js 에 있다.
import { bindKeep, dice, font, pauseLabel, preload, sequence } from '../kit.js';
import { drawCard } from './card.js';
import { STAGE } from './stage.js';
import { ALT, ECHO, FROM, THINGS } from './things.js';

const SEASONS = { spring: '봄', summer: '여름', autumn: '가을', winter: '겨울' };
const TO = { summer: '여름으로 넘어가기', autumn: '가을로 넘어가기', winter: '겨울로 넘어가기' };
/** 표지와 장면 1~10 의 하늘에서 떨어지는 것 */
const FALL = ['petal', 'petal', 'petal', 'firefly', 'glint', 'glint', 'leaf', 'rain', 'leaf', 'snow', 'snow'];
const eul = word => ((word.charCodeAt(word.length - 1) - 0xac00) % 28 ? '을' : '를');
const url = name => `assets/mr-${name}.webp`;

export default function show(game) {
  const { esc, count } = game;
  const beats = sequence(game);
  let section, stage, busy = false;
  font('mr-jua', import('../fonts/jua.js'));

  // ── 그림 ───────────────────────────────────────────
  /** 장면 그림 이름. 5장면은 앞 선택에 따라, 7·9장면은 시점에 따라 상대가 바뀐다 */
  function shot(i, state) {
    const view = game.view.toLowerCase();
    if (i === 4 && state === 'a') {
      const axis = game.scene(FROM[4]).picked.axis;
      return axis === 'C' ? '5-a-c' : `5-a-${axis.toLowerCase()}-${view}`;
    }
    return `${i + 1}-${state}${i === 6 || i === 8 ? `-${view}` : ''}`;
  }
  const urls = name => [url(name), ...(STAGE[name].rect ? [url(`${name}-2`)] : [])];
  const thing = (i, option) => {
    const echo = ECHO[i] && game.scene(FROM[i]).picked?.axis === option.axis;
    const [file, name] = (echo ? ECHO[i] : THINGS[i])[option.axis];
    return { src: url(`o-${file}`), name };
  };
  const frames = (name, alt = '') => {
    const { rect } = STAGE[name];
    return `<img class="mr-f1" src="${url(name)}" alt="${esc(alt)}">${rect ? `<img class="mr-f2" src="${url(`${name}-2`)}" alt="" style="left:${rect[0]}%;top:${rect[1]}%;width:${rect[2]}%;height:${rect[3]}%">` : ''}`;
  };
  /** 물건 그림의 바닥 가운데는 그림의 (46.5%, 72%) 자리다 */
  const put = ([x, y], w) => `left:${(x - w * 0.465).toFixed(2)}%;top:${(y - w * 0.72).toFixed(2)}%;width:${w.toFixed(2)}%`;
  /** 누르는 자리는 옆 물건과 겹치지 않게 그림보다 좁게 잡고, 그림은 그 안에서 넘치게 놓는다 */
  function press(spots, k, w) {
    const [x, y] = spots[k];
    const near = Math.min(...spots.filter((_, j) => j !== k).map(s => Math.abs(s[0] - x)));
    const half = Math.min(w * 0.44, Math.max(9, near / 2));
    const wide = half * 2;
    return {
      at: `left:${(x - half).toFixed(2)}%;top:${(y - w * 0.56).toFixed(2)}%;width:${wide.toFixed(2)}%;height:${(w * 0.72).toFixed(2)}%`,
      img: `left:${((half - w * 0.465) / wide * 100).toFixed(1)}%;top:${(-0.16 / 0.72 * 100).toFixed(1)}%;width:${(w / wide * 100).toFixed(1)}%`,
    };
  }
  const bits = (n, salt, kind) => `<span class="mr-bits ${kind}" aria-hidden="true">${Array.from({ length: n }, (_, k) => `<i style="--x:${(dice(k, salt) * 100).toFixed(1)}%;--d:${dice(k, salt + 3).toFixed(2)};--z:${(0.6 + dice(k, salt + 7) * 0.8).toFixed(2)}"></i>`).join('')}</span>`;

  function sky(key, season) {
    const old = stage.querySelector('.mr-sky');
    const el = document.createElement('div');
    el.className = 'mr-sky';
    el.dataset.sky = key;
    el.innerHTML = `<b class="mr-orb"></b>${bits(18, 5, FALL[key] ?? 'snow')}`;
    stage.dataset.sky = key;
    stage.dataset.season = season;
    if (old) old.after(el);
    else stage.prepend(el);
    if (game.still()) old?.remove();
    else game.later(() => old?.remove(), 950);
  }

  // ── 표지 ───────────────────────────────────────────
  function cover() {
    beats.stop();
    const { work, begun, step } = game;
    section = game.mount(`
      <div class="mr-cover" data-sky="0">
        ${bits(18, 2, FALL[0])}
        <div class="mr-col">
        <h1 class="mr-title" aria-label="${esc(work.title)}">${work.title.split(' ').map((w, i) => `<span aria-hidden="true">${[...w].map((c, k) => `<b style="--n:${i * 2 + k}">${esc(c)}</b>`).join('')}</span>`).join(' ')}</h1>
        <p class="mr-lead">${esc(work.lead)}</p>
        <div class="mr-set swap">${frames('0', ALT[0])}</div>
        </div>
        <div class="mr-col">
        <form class="mr-form">
          <fieldset><legend>누구로 살아 볼까요?</legend>
            ${['W', 'M'].map(v => `<label class="mr-who"><input type="radio" name="view" value="${v}"${game.view === v ? ' checked' : ''}><img src="${url(v.toLowerCase())}" alt=""><span><b>${esc(work.views[v].label)}</b>${esc(work.views[v].about)}</span></label>`).join('')}
          </fieldset>
          <p class="mr-warn" role="status"></p>
          <div class="mr-name"><label for="mr-name">내 이름</label><input id="mr-name" maxlength="10" autocomplete="off" placeholder="비워 둬도 돼요" value="${esc(game.name)}"></div>
          <button class="mr-btn">${begun ? `${step + 1}번째 장면부터 이어서` : '문 열고 식탁 받기'}</button>
        </form>
        <p class="mr-teaser">${esc(work.teaser)}</p>
        <p class="mr-small">${esc([work.length, work.note].filter(Boolean).join(' · '))}</p>
        <p class="mr-links">${begun ? '<button type="button" data-again>처음부터 다시</button>' : ''}<button type="button" data-exit>다른 테스트 보기</button></p>
        </div>
      </div>`);
    const form = section.querySelector('form');
    const picked = () => form.querySelector('[name=view]:checked').value;
    form.addEventListener('change', () => {
      const other = begun && picked() !== game.view;
      section.querySelector('.mr-warn').textContent = other ? '주인공을 바꾸면 처음부터 다시 시작해요.' : '';
      form.querySelector('.mr-btn').textContent = other || !begun ? '문 열고 식탁 받기' : `${step + 1}번째 장면부터 이어서`;
    });
    form.onsubmit = e => {
      e.preventDefault();
      if (game.early()) return;
      game.setView(picked());
      game.setName(section.querySelector('#mr-name').value);
      house();
      scene(true);
    };
    section.querySelector('[data-again]')?.addEventListener('click', () => { game.restart(); cover(); });
    section.querySelector('[data-exit]').onclick = game.exit;
    preload([...urls(shot(step, 'a')), ...things(step)]);
  }
  const things = i => game.scene(i).options.map(o => thing(i, o).src);

  // ── 무대 ───────────────────────────────────────────
  function house() {
    section = game.mount(`
      <div class="mr-stage">
        <header class="mr-bar">
          <button type="button" class="mr-key" data-back aria-label="앞 장면으로">‹</button>
          <p class="mr-count"></p>
          <button type="button" class="mr-key" data-still></button>
          <button type="button" class="mr-key" data-exit aria-label="목록으로">×</button>
        </header>
        <ol class="mr-shelf" aria-label="선반에 모은 물건">${Array.from({ length: count }, (_, i) => `<li data-season="${game.work.scenes[i].season}"></li>`).join('')}</ol>
        <div class="mr-air" aria-live="polite"></div>
        <div class="mr-floor"></div>
        <div class="mr-panel" role="status"></div>
      </div>`);
    stage = section.querySelector('.mr-stage');
    const pause = section.querySelector('[data-still]');
    const paint = () => { pause.textContent = game.still() ? '▶' : '❚❚'; pause.setAttribute('aria-label', pauseLabel(game)); stage.classList.toggle('still', game.still()); };
    pause.onclick = () => { game.setStill(!game.still()); paint(); if (game.still()) beats.skip(); };
    paint();
    section.querySelector('[data-exit]').onclick = game.exit;
    section.querySelector('[data-back]').onclick = () => {
      if (busy) return;
      if (!game.back()) cover();
      else scene(false);
    };
    stage.addEventListener('click', e => { if (!e.target.closest('button') && !game.early()) beats.step(); });
  }

  function shelf(i) {
    section.querySelectorAll('.mr-shelf li').forEach((li, k) => {
      const option = game.picks[k] && k < i ? game.scene(k).picked : null;
      const t = option && thing(k, option);
      li.className = k === i ? 'now' : '';
      li.innerHTML = t ? `<img src="${t.src}" alt="${esc(t.name)}">` : '';
    });
    const left = count - i - 1;
    section.querySelector('.mr-count').innerHTML = `<b>${i + 1}/${count}</b> ${left ? `${left}장면 남았어요` : '마지막 장면이에요'}`;
    section.querySelector('[data-back]').setAttribute('aria-label', i ? '앞 장면으로' : '표지로');
  }

  /** 새 무대가 돌림판을 타고 들어온다 */
  function arrive(name, alt, forward = true) {
    const floor = section.querySelector('.mr-floor');
    const [old, ...gone] = [...floor.querySelectorAll('.mr-set')].reverse();
    gone.forEach(el => el.remove()); // 빠르게 넘기면 아직 나가는 중인 무대가 남아 있다
    const el = document.createElement('div');
    el.className = 'mr-set';
    el.dataset.shot = name;
    el.innerHTML = `<div class="mr-pic">${frames(name, alt)}</div>`;
    if (!game.still()) {
      el.classList.add(forward ? 'from-right' : 'from-left');
      if (old) {
        old.inert = true;
        old.className = `mr-set ${forward ? 'to-left' : 'to-right'}`;
        game.later(() => old.remove(), 700);
      }
    } else old?.remove();
    floor.append(el);
    return el;
  }

  /** 상대가 앉은 쪽. 7장면은 늘 상대가 오른쪽, 5장면은 되풀이된 답이 있을 때 오른쪽이다 */
  const partnerRight = i => game.view === 'W' || i === 6 || (i === 4 && game.scene(FROM[4]).picked.axis !== 'C');
  const seat = (i, line) => (line.side === 'other' ? 'mid' : (line.side === 'you') === partnerRight(i) ? 'right' : 'left');
  const words = (i, line) => (line.side === 'story' ? `<p class="mr-line mr-tell">${esc(line.text)}</p>` : `<p class="mr-line mr-talk ${seat(i, line)} ${line.side}"><b>${esc(line.name)}</b>${esc(line.text)}</p>`);

  function scene(forward) {
    const i = game.step;
    const s = game.scene();
    const before = i ? game.work.scenes[i - 1].season : '';
    const opening = forward && s.season !== before;
    const air = section.querySelector('.mr-air');
    const panel = section.querySelector('.mr-panel');
    busy = false;
    shelf(i);
    sky(i + 1, s.season);
    stage.classList.remove('ask', 'told', 'end', 'reread');
    panel.innerHTML = '';
    air.innerHTML = `<p class="mr-where">${esc(s.where)}</p>`;
    section.querySelector('.mr-season')?.remove();
    if (opening && !game.still()) {
      stage.insertAdjacentHTML('beforeend', `<div class="mr-season" aria-hidden="true"><img src="${url(`s-${s.season}`)}" alt=""><b>${SEASONS[s.season]}</b></div>`);
      const card = section.querySelector('.mr-season');
      game.later(() => card.remove(), 1750);
    }
    const name = shot(i, 'a');
    const set = arrive(name, ALT[i + 1], forward);
    const { spots, w } = STAGE[name];
    set.insertAdjacentHTML('beforeend', `<div class="mr-things" role="group" aria-label="${esc(s.ask)}" inert>${s.options.map((o, k) => {
      const t = thing(i, o);
      const { at, img } = press(spots, k, w);
      return `<button type="button" class="mr-thing" data-option="${o.id}" aria-label="${esc(`${t.name}. ${o.label}`)}" aria-pressed="false" style="${at};--k:${k}"><img src="${t.src}" alt="" style="${img}"><span aria-hidden="true">${esc(t.name)}</span></button>`;
    }).join('')}</div>`);
    set.querySelectorAll('.mr-thing').forEach(b => { b.onclick = () => hold(b); });
    if (i + 1 < count) preload([...urls(shot(i, 'b'))]);
    let wait = opening ? 1500 : forward ? 620 : 350;
    const steps = s.lines.map((line, k) => {
      const step = [wait, () => {
        const said = air.querySelectorAll('.mr-line');
        if (k > 1) said[k - 2].classList.add('past');
        air.insertAdjacentHTML('beforeend', words(i, line));
        game.fresh();
      }];
      wait = 700 + Math.min(3000, line.text.length * 46);
      return step;
    });
    beats.play([...steps, [wait, ask]]);
  }

  /** 식탁 쪽으로 다가가고 물건 셋이 내려앉는다 */
  function ask() {
    const s = game.scene();
    const air = section.querySelector('.mr-air');
    stage.classList.add('ask');
    const said = [...air.querySelectorAll('.mr-line')];
    said.slice(0, -1).forEach(p => p.classList.add('past'));
    air.insertAdjacentHTML('beforeend', `<h2 class="mr-ask" tabindex="-1">${esc(s.ask)}</h2>`);
    if (said.length > 1 && !game.still()) {
      air.insertAdjacentHTML('beforeend', '<button type="button" class="mr-again" aria-expanded="false">앞 이야기 다시 보기</button>');
      const again = air.querySelector('.mr-again');
      again.onclick = () => {
        const open = stage.classList.toggle('reread');
        again.setAttribute('aria-expanded', open);
        again.textContent = open ? '이야기 접기' : '앞 이야기 다시 보기';
      };
    }
    section.querySelector('.mr-set:last-child .mr-things').inert = false; // 나가는 중인 앞 무대가 아니라 지금 무대
    section.querySelector('.mr-panel').innerHTML = `<p class="mr-hint">${s.picked ? `지난번엔 ${esc(thing(game.step, s.picked).name)}${eul(thing(game.step, s.picked).name)} 골랐어요` : '식탁 위 물건을 눌러 보세요'}</p>`;
    game.fresh();
    air.querySelector('h2').focus({ preventScroll: true });
  }

  /** 물건을 집으면 그 물건이 하려는 말이 나온다 */
  function hold(button) {
    if (busy || game.early()) return;
    const option = game.scene().options.find(o => o.id === button.dataset.option);
    section.querySelectorAll('.mr-thing').forEach(b => { const on = b === button; b.setAttribute('aria-pressed', on); b.classList.toggle('held', on); });
    const panel = section.querySelector('.mr-panel');
    panel.innerHTML = `<p class="mr-idea">${esc(option.label)}</p><button type="button" class="mr-btn" data-yes>이걸로 정하기</button>`;
    panel.querySelector('[data-yes]').onclick = () => { if (!game.early()) decide(button, option); };
    lift(button.closest('.mr-set'), panel);
    game.fresh();
  }

  /** 아래 칸이 커져도 물건 이름표가 가려지지 않게, 가려지는 만큼만 무대를 올린다 (움직이는 중에도 맞도록 offset으로 잰다) */
  function lift(set, panel) {
    const size = set.offsetHeight;
    const low = Math.min(...[...set.querySelectorAll('.mr-thing')].map(t => { const tag = t.querySelector('span'); return size - t.offsetTop - tag.offsetTop - tag.offsetHeight; }));
    // marriage.css의 scale(1.12), transform-origin 66%와 짝이다
    const need = (panel.offsetHeight + 10 - (size * .34 - 1.12 * (size * .34 - low))) / 1.12;
    set.style.setProperty('--up', size ? `${-Math.min(size * .38, Math.max(size * .05, need)).toFixed(1)}px` : '-12.5%');
  }

  function decide(button, { id }) {
    if (busy) return;
    busy = true;
    const i = game.step;
    const option = game.pick(id);
    const t = thing(i, option);
    const set = button.closest('.mr-set');
    const name = shot(i, 'b');
    set.querySelector('.mr-things').inert = true;
    set.classList.add('done');
    const air = section.querySelector('.mr-air');
    const me = partnerRight(i) ? 'left' : 'right';
    const last = i === count - 1;
    const upcoming = last ? null : game.scene(i + 1);
    if (!last) preload([...urls(shot(i + 1, 'a')), ...things(i + 1)]);
    else preload([url('e')]);
    fly(button.querySelector('img'), section.querySelectorAll('.mr-shelf li')[i], t);
    const react = () => {
      set.querySelector('.mr-pic').innerHTML = frames(name);
      stage.classList.remove('ask', 'reread');
      stage.classList.add('told');
      air.innerHTML = `<p class="mr-where">${esc(game.scene(i).where)}</p><p class="mr-line mr-talk me ${me}"><b>${esc(game.me)}</b>${esc(option.label)}</p>`;
      const next = last ? '일 년 치 물건 모으기' : upcoming.season !== game.scene(i).season ? TO[upcoming.season] : '다음 장면';
      const panel = section.querySelector('.mr-panel');
      panel.innerHTML = `<p class="mr-react">${esc(option.reaction)}</p><button type="button" class="mr-btn" data-next>${next}</button>`;
      const go = panel.querySelector('[data-next]');
      go.onclick = () => {
        if (game.early()) return;
        go.disabled = true;
        if (game.next() === 'result') finale();
        else scene(true);
      };
      busy = false;
      game.fresh();
      go.focus({ preventScroll: true });
    };
    if (game.still()) react();
    else game.later(react, 520);
  }

  /** 고른 물건이 선반 칸으로 날아간다 */
  function fly(from, slot, { src, name }) {
    const land = () => { slot.innerHTML = `<img class="new" src="${src}" alt="${esc(name)}">`; };
    if (game.still() || !from.animate) return land();
    const a = from.getBoundingClientRect();
    const b = slot.getBoundingClientRect();
    const home = stage.getBoundingClientRect();
    const ghost = from.cloneNode();
    ghost.className = 'mr-fly';
    ghost.style.cssText = `left:${a.left - home.left}px;top:${a.top - home.top}px;width:${a.width}px`;
    stage.append(ghost);
    const dx = b.left + b.width / 2 - a.left - a.width / 2;
    const dy = b.top + b.height / 2 - a.top - a.height / 2;
    ghost.animate([
      { transform: 'none', easing: 'cubic-bezier(.3,-.4,.6,1)' },
      { transform: `translate(${dx * 0.45}px, ${dy * 0.7 - 40}px) scale(.8) rotate(-14deg)`, offset: 0.55, easing: 'cubic-bezier(.4,0,.8,1)' },
      { transform: `translate(${dx}px, ${dy}px) scale(${b.width / a.width}) rotate(0deg)` },
    ], { duration: 820, fill: 'forwards' });
    game.later(() => { ghost.remove(); land(); }, 820);
  }

  // ── 마지막: 선반의 물건이 하나씩 식탁으로 돌아온다 ─────────────
  function finale() {
    beats.stop();
    sky('e', 'winter');
    stage.classList.remove('ask', 'told');
    stage.classList.add('end');
    section.querySelector('.mr-count').innerHTML = `<b>${count}/${count}</b> 네 계절이 지났어요`;
    section.querySelector('.mr-panel').innerHTML = '';
    section.querySelector('[data-back]').hidden = true;
    const air = section.querySelector('.mr-air');
    air.innerHTML = '<p class="mr-line mr-tell">일 년 동안 고른 물건이 식탁으로 돌아온다.</p>';
    const set = arrive('e', ALT.e);
    const { spots, w } = STAGE.e;
    const slots = [...section.querySelectorAll('.mr-shelf li')];
    const all = game.picks.map((_, i) => ({ ...thing(i, game.scene(i).picked), at: spots[i] }));
    set.insertAdjacentHTML('beforeend', `<div class="mr-things all" aria-label="${esc(all.map(t => t.name).join(', '))}" role="img">${all.map((t, i) => `<img class="mr-back" src="${t.src}" alt="" style="${put(t.at, w * 0.66)};z-index:${i < 5 ? 1 : 2}">`).join('')}</div>`);
    const items = set.querySelectorAll('.mr-back');
    beats.play([
      ...[...items].map((item, i) => [i ? 340 : 900, () => { item.classList.add('on'); slots[i].innerHTML = ''; slots[i].className = 'gone'; }]),
      [850, () => {
        air.insertAdjacentHTML('beforeend', '<h2 class="mr-ask" tabindex="-1">이 식탁에서 우리는 어떤 부부였을까?</h2>');
        const panel = section.querySelector('.mr-panel');
        panel.innerHTML = '<button type="button" class="mr-btn">우리 집 이야기 보기</button>';
        panel.querySelector('button').onclick = () => { if (!game.early()) result(); };
        game.fresh();
        panel.querySelector('button').focus({ preventScroll: true });
      }],
    ]);
  }

  // ── 결과: 네 칸짜리 점토 장식장 ─────────────────────────
  function result() {
    beats.stop();
    const r = game.result();
    const art = `r${r.found.key}`;
    const picked = game.picks.map((_, i) => { const s = game.scene(i); return { season: s.season, ...thing(i, s.picked), label: s.picked.label }; });
    section = game.mount(`
      <div class="mr-result${game.still() ? ' still' : ''}">
        <div class="mr-house">
          <div class="mr-roof" aria-hidden="true"></div>
          <div class="mr-room">
            <div class="mr-set"><div class="mr-pic">${frames(art, ALT[art])}</div></div>
            <h1 class="mr-title" tabindex="-1" aria-label="${esc(r.title)}">${r.title.split(' ').map((w, i) => `<span aria-hidden="true">${[...w].map((c, k) => `<b style="--n:${i * 2 + k}">${esc(c)}</b>`).join('')}</span>`).join(' ')}</h1>
            <p class="mr-copy">${esc(r.copy)}</p>
          </div>
          <div class="mr-story">${r.epilogue.map(t => `<p>${esc(t)}</p>`).join('')}</div>
          <h2 class="mr-head">우리 집 네 계절</h2>
          <div class="mr-year">${Object.entries(SEASONS).map(([key, name]) => `<section class="mr-box ${key}"><h3><img src="${url(`s-${key}`)}" alt="">${name}</h3><ul>${picked.filter(t => t.season === key).map(t => `<li><img src="${t.src}" alt=""><span><b>${esc(t.name)}</b>${esc(t.label)}</span></li>`).join('')}</ul></section>`).join('')}</div>
          <div class="mr-drawer"><h2>내 선택이 말해 준 것</h2><ul>${r.notes.map(t => `<li>${esc(t)}</li>`).join('')}</ul></div>
          <div class="mr-drawer word"><h2>현실에서 써 볼 한마디</h2><p>${esc(r.word)}</p></div>
        </div>
        <div class="mr-keep">
          <button type="button" class="mr-btn" data-share>친구에게 보내기</button>
          <button type="button" class="mr-btn alt" data-save>그림으로 저장</button>
          <button type="button" class="mr-btn alt" data-retry>갈림길부터 다시</button>
          <button type="button" class="mr-btn alt" data-again>처음부터 다시</button>
        </div>
        <p class="mr-state" role="status" data-status></p>
        <textarea data-manual hidden readonly aria-label="공유 문구"></textarea>
        <p class="mr-links"><button type="button" data-exit>다른 테스트 보기</button></p>
      </div>`, 'h1');
    section.querySelector('[data-retry]').onclick = () => { game.retry(); house(); scene(true); };
    section.querySelector('[data-again]').onclick = () => { game.restart(); cover(); };
    section.querySelector('[data-exit]').onclick = game.exit;
    bindKeep(game, section, () => drawCard({ title: r.title, copy: r.copy, art: url(art), things: picked.map(t => t.src) }));
  }

  if (game.done) result();
  else cover();
}
