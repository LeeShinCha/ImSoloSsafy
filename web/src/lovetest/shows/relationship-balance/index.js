// 연애 의존도: 사람 없이 도형과 색면만 있는 포스터. 도형을 끌어 정도를 정하면 그 모양 그대로 한 칸이 되고, 열두 칸이 모여 한 장의 포스터가 된다.
import { wrap } from '../../card.js';
import { BLACK, BLUE, CREAM, GREEN, PINK, POSTERS, YELLOW, collage, cover as coverArt, poster } from './posters.js';

const END = { own: [GREEN, '#ffffff'], tune: [YELLOW, BLACK], charge: [PINK, BLACK], check: [BLUE, '#ffffff'] };

export default function show(game) {
  const { esc } = game;
  let box;
  let before = CREAM; // 앞 화면의 색 위로 다음 색면이 밀려온다
  const $ = sel => box.querySelector(sel);
  const on = (sel, act) => box.querySelectorAll(sel).forEach(b => { b.onclick = () => (game.early() ? undefined : act(b)); });
  const answers = (until = game.picks.length) => game.picks.slice(0, until).map((_, i) => Number(game.scene(i).picked.axis));
  const stillButton = () => `<button type="button" class="rb-mini" data-still aria-label="${game.still() ? '움직이기' : '움직임 멈추기'}">${game.still() ? '▶' : 'Ⅱ'}</button>`;
  const onStill = again => on('[data-still]', () => { game.setStill(!game.still()); again(); });
  const page = (bg, ink, html, focus, kind = '') => {
    box = game.mount(`<div class="rb-wall" style="background:${before}"><div class="rb-page ${kind}" data-way="${game.step % 4}" style="--bg:${bg};--on:${ink}">${html}</div></div>`, focus);
    before = bg;
  };

  const cover = () => {
    const { work } = game;
    page(BLUE, '#ffffff', `<div class="rb-text"><h2 tabindex="-1">${esc(work.title).replace(/ /g, '<br>')}</h2><p>${esc(work.teaser)}</p></div>
      <div class="rb-stage">${coverArt()}</div>
      <div class="rb-foot"><p>${esc(work.hint)}</p><button type="button" class="rb-main" data-go>${game.begun ? `${game.step + 1}번째 장부터 이어서` : '첫 장 넘기기'}</button>
      <div class="rb-row">${game.begun ? '<button type="button" data-restart>처음부터</button>' : ''}<button type="button" data-exit>목록으로</button>${stillButton()}</div><small>${esc(work.length)} · ${esc(work.note)}</small></div>`, 'h2', 'rb-cover');
    on('[data-go]', scene);
    on('[data-restart]', () => { game.restart(); scene(); });
    on('[data-exit]', game.exit);
    onStill(cover);
  };

  const scene = () => (game.scene().picked ? placed(false) : ask());

  /* ── 도형을 끌어 정한다 ── */
  const ask = () => {
    const s = game.scene();
    const { bg, ink, draw, drag, hint } = POSTERS[game.step];
    let value = s.picked ? Number(s.picked.axis) : null;
    let u = value ?? 1.5;
    let held = false;
    page(bg, ink, `<div class="rb-bar"><button type="button" class="rb-mini" data-back aria-label="${game.step ? '앞 장으로' : '표지로'}">←</button><b>${String(game.step + 1).padStart(2, '0')}</b><span>${esc(game.remaining())}</span>${stillButton()}</div>
      <div class="rb-text"><h2 tabindex="-1">${esc(s.ask)}</h2></div>
      <div class="rb-stage rb-hold" data-drag="${drag}">${poster(game.step, u)}<p class="rb-hint">${esc(hint)}</p></div>
      <div class="rb-foot"><div class="rb-steps" role="group" aria-label="정도">${s.options.map(o => `<button type="button" data-option="${esc(o.id)}" aria-pressed="${value === Number(o.axis)}">${esc(o.label)}</button>`).join('')}</div>
      <button type="button" class="rb-main" data-set ${value === null ? 'disabled' : ''}>${value === null ? '정도를 정해 주세요' : '이만큼'}</button></div>`, 'h2');
    const stage = $('.rb-stage');
    const svg = stage.querySelector('svg');
    const paint = () => { svg.innerHTML = `<rect width="400" height="400" fill="${bg}"/>${draw(u)}`; };

    let run = 0;
    /** u 를 to 까지 튕기듯 옮긴다 */
    const slide = to => {
      run += 1;
      const mine = run;
      if (game.still()) { u = to; paint(); return; }
      const from = u;
      const began = performance.now();
      const tick = now => {
        if (mine !== run || !svg.isConnected) return;
        const t = Math.min(1, (now - began) / 420);
        u = Math.min(3, Math.max(0, from + (to - from) * (1 + 2.2 * (t - 1) ** 3 + 1.2 * (t - 1) ** 2)));
        if (t === 1) u = to;
        paint();
        if (t < 1) requestAnimationFrame(tick);
      };
      requestAnimationFrame(tick);
    };
    /** 손대기 전에는 제자리에서 조금씩 흔들려 끌 수 있다는 것을 알려 준다 */
    const sway = now => {
      if (run || held || !svg.isConnected) return;
      u = 1.5 + Math.sin(now / 520) * 0.32;
      paint();
      requestAnimationFrame(sway);
    };
    if (value === null && !game.still()) requestAnimationFrame(sway);

    const mark = v => {
      value = v;
      stage.classList.add('touched');
      box.querySelectorAll('[data-option]').forEach((b, i) => b.setAttribute('aria-pressed', String(i === v)));
      $('[data-set]').disabled = false;
      $('[data-set]').textContent = '이만큼';
    };
    const read = e => {
      const r = svg.getBoundingClientRect();
      const side = Math.min(r.width, r.height); // 그림은 칸 가운데의 정사각형에 그려진다
      const x = (e.clientX - r.left - (r.width - side) / 2) / side;
      const y = (e.clientY - r.top - (r.height - side) / 2) / side;
      const k = { x, y, up: 1 - y, xy: (x + y) / 2 }[drag];
      u = Math.min(3, Math.max(0, ((k - 0.14) / 0.72) * 3));
      paint();
      mark(Math.round(u));
    };
    stage.onpointerdown = e => {
      if (game.early() || e.button) return;
      held = true;
      run += 1;
      stage.setPointerCapture(e.pointerId);
      read(e);
    };
    stage.onpointermove = e => { if (held) read(e); };
    stage.onpointerup = () => { if (held) { held = false; slide(value); } };
    stage.onpointercancel = stage.onpointerup;
    on('[data-option]', b => { const v = s.options.findIndex(o => o.id === b.dataset.option); mark(v); slide(v); });
    on('[data-set]', () => { game.pick(s.options[value].id); placed(true); });
    on('[data-back]', () => (game.back() ? scene() : cover()));
    onStill(ask);
  };

  /* ── 큰 포스터의 한 칸이 된다 ── */
  const placed = fresh => {
    const s = game.scene();
    const { bg, ink } = POSTERS[game.step];
    const last = game.step === game.count - 1;
    const [label, memo] = s.picked.reaction.split(/: (.*)/s);
    page(bg, ink, `<div class="rb-bar"><button type="button" class="rb-mini" data-back aria-label="${game.step ? '앞 장으로' : '표지로'}">←</button><b>${String(game.step + 1).padStart(2, '0')}</b><span>${esc(game.remaining())}</span>${stillButton()}</div>
      <div class="rb-stage rb-made" style="--col:${game.step % 3};--row:${Math.floor(game.step / 3)}"><div class="rb-sheet">${collage(answers(game.step + 1))}<i class="${fresh ? 'land' : ''}"></i></div></div>
      <div class="rb-text"><p class="rb-chose">${esc(s.picked.label)}</p><h2 tabindex="-1" role="status">${esc(memo)}</h2><small>${esc(label)}</small></div>
      <div class="rb-foot"><div class="rb-row"><button type="button" data-again>다시 맞추기</button><button type="button" class="rb-main" data-next>${last ? '포스터 보기' : '다음 장'}</button></div></div>`, '[data-next]', 'rb-placed');
    if (fresh) $('.rb-made i').innerHTML = poster(game.step, Number(s.picked.axis));
    on('[data-next]', () => (game.next() === 'result' ? result() : scene()));
    on('[data-again]', ask);
    on('[data-back]', () => (game.back() ? scene() : cover()));
    onStill(() => placed(false));
  };

  /* ── 완성한 포스터 ── */
  const result = () => {
    const r = game.result();
    const [bg, ink] = END[r.found.key];
    const tries = r.tries ?? [];
    page(bg, ink, `<div class="rb-final"><div class="rb-print" role="img" aria-label="열두 번의 답이 모인 도형 포스터">${collage(answers())}</div>
      <div class="rb-text"><small>${esc(game.work.title)}</small><h2 tabindex="-1">${esc(r.title)}</h2><p>${esc(r.copy)}</p>${r.epilogue.map(text => `<p>${esc(text)}</p>`).join('')}</div></div>
      <div class="rb-more"><section><h3>영역별로 본 달력</h3><div class="rb-areas">${r.areas.map(a => `<div${a.top ? ' class="top"' : ''}><i style="--h:${a.point / 12}"></i><b>${a.point}<small>/12</small></b><span>${esc(a.label)}</span></div>`).join('')}</div></section>
      <section><h3>내 선택이 말해 준 것</h3>${r.notes.map(text => `<p>${esc(text)}</p>`).join('')}</section>
      <section>${tries.length ? `<h3>이번 주 작은 실험</h3>${tries.length > 1 ? `<div class="rb-row">${tries.map((t, i) => `<button type="button" data-try="${i}" aria-pressed="${i === 0}">${esc(t.label)}</button>`).join('')}</div>` : ''}<p class="rb-word" aria-live="polite">${esc(tries[0].text)}</p>` : `<h3>오늘의 한 가지</h3><p class="rb-word">${esc(r.word)}</p>`}</section></div>
      <div class="rb-foot"><div class="rb-row"><button type="button" class="rb-main" data-save>포스터 저장</button><button type="button" data-share>공유하기</button><button type="button" data-restart>다시 하기</button><button type="button" data-exit>목록으로</button></div>
      <p class="rb-status" role="status"></p><textarea readonly hidden aria-label="공유 문구"></textarea><small>${esc(game.work.note)}</small></div>`, 'h2', 'rb-result');
    const status = text => { $('.rb-status').textContent = text; };
    on('[data-try]', b => {
      box.querySelectorAll('[data-try]').forEach(o => o.setAttribute('aria-pressed', String(o === b)));
      $('.rb-word').textContent = tries[b.dataset.try].text;
    });
    on('[data-share]', async () => {
      const { how, text } = await game.share();
      if (how === 'copied') status('공유 문구를 복사했어요.');
      if (how !== 'manual') return;
      const area = $('textarea');
      area.value = text;
      area.hidden = false;
      area.select();
      status('아래 문구를 복사해 주세요.');
    });
    on('[data-save]', async () => {
      try { await game.saveCard(await card(r, bg, ink)); status('포스터를 저장했어요.'); } catch { status('그림을 만들지 못했어요. 화면을 캡처해 주세요.'); }
    });
    on('[data-restart]', () => { game.restart(); cover(); });
    on('[data-exit]', game.exit);
  };

  /** 저장할 그림: 완성한 포스터. 점수는 넣지 않는다 */
  const card = async (r, bg, ink) => {
    const image = new Image();
    image.src = `data:image/svg+xml,${encodeURIComponent(collage(answers()).replace('<svg ', '<svg width="750" height="1000" '))}`;
    await image.decode();
    const canvas = document.createElement('canvas');
    canvas.width = 1080;
    canvas.height = 1350;
    const g = canvas.getContext('2d');
    g.fillStyle = bg;
    g.fillRect(0, 0, 1080, 1350);
    g.drawImage(image, 330, 0, 750, 1000);
    g.fillStyle = ink;
    const put = (text, x, y, size, weight, width, limit) => {
      g.font = `${weight} ${size}px 'Malgun Gothic', 'Apple SD Gothic Neo', system-ui, sans-serif`;
      wrap(t => g.measureText(t).width, text, width).slice(0, limit).forEach((line, i) => g.fillText(line, x, y + i * size * 1.3));
    };
    put(game.work.title, 60, 90, 34, 800, 230, 3);
    put(r.title, 60, 1130, 92, 900, 960, 1);
    put(r.copy, 60, 1206, 36, 500, 960, 1);
    put('나는 쏠로싸피', 60, 1290, 28, 800, 960, 1);
    return canvas;
  };

  if (game.done) result();
  else cover();
}
