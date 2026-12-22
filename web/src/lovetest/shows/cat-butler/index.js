// 집사: 먹선으로 그린 세로 웹툰. 아래로 내려 읽다가 빈칸을 만나면 집사가 할 일을 고르고, 고른 그림이 그 칸에 그려진다. 지난 화는 위에 그대로 남는다.
import { wrap } from '../../card.js';
import { mark, panel } from './ink.js';
import { COVER, RESULTS, SCENES } from './scenes.js';

const HAND = "'Nanum Pen Script', Gungsuh, '궁서', GungSeo, 'Nanum Myeongjo', serif";
const paw = () => `<svg class="cb-paw" viewBox="-20 -22 40 40" aria-hidden="true">${mark(0, 0)}</svg>`;

export default function show(game) {
  const { esc } = game;
  let box;
  let watch;
  const $ = sel => box.querySelector(sel);
  const on = (sel, act, root = box) => root.querySelectorAll(sel).forEach(b => { b.onclick = () => (game.early() ? undefined : act(b)); });
  const art = (piece, id, alt) => panel(piece.draw, { ...piece, id, alt: esc(alt) });
  const stillButton = () => `<button type="button" class="cb-mini" data-still aria-pressed="${game.still()}">${game.still() ? '움직이기' : '멈추기'}</button>`;

  /** 보이기 시작한 칸을 그 자리에서 그려 나간다 */
  const drawLater = root => {
    if (game.still()) return;
    watch ??= new IntersectionObserver(seen => seen.forEach(({ isIntersecting, target }) => {
      if (!isIntersecting) return;
      watch.unobserve(target);
      target.classList.replace('wait', 'go');
    }), { threshold: 0.25 });
    root.querySelectorAll('.cb-panel').forEach(p => { p.classList.add('wait'); watch.observe(p); });
  };

  /* ── 표지 ── */
  const cover = () => {
    const { work } = game;
    box = game.mount(`<div class="cb-cover"><div class="cb-title"><h2 tabindex="-1">${esc(work.title)}</h2><p>${esc(work.lead)}</p></div>
      <div class="cb-panel">${art(COVER, 'cover', work.cover.alt)}</div>
      <p class="cb-say">${esc(work.teaser.replace(/[“”]/g, ''))}</p>
      <button type="button" class="cb-main" data-go>${game.begun ? `${game.step + 1}번째 칸부터 이어 보기` : '첫 칸부터 보기'}</button>
      <div class="cb-row">${game.begun ? '<button type="button" data-restart>처음부터</button>' : ''}<button type="button" data-exit>목록으로</button>${stillButton()}</div>
      <p class="cb-small">${esc(work.length)} · ${esc(work.note)}</p></div>`, 'h2');
    drawLater(box);
    on('[data-go]', strip);
    on('[data-restart]', () => { game.restart(); strip(); });
    on('[data-exit]', game.exit);
    on('[data-still]', () => { game.setStill(!game.still()); cover(); });
  };

  /* ── 웹툰 ── */
  const chosen = (i, s) => {
    const { picked } = s;
    return `<div class="cb-panel done">${art(SCENES[i][picked.axis], `${i}${picked.axis}`, picked.label)}</div>
      <p class="cb-did"><b>집사</b> ${esc(picked.label)}</p><p class="cb-say" role="status">${paw()}${esc(picked.reaction)}</p>
      <div class="cb-row"><button type="button" class="cb-erase" data-erase="${i}">지우개</button>${i === game.step ? `<button type="button" class="cb-main" data-next>${i === game.count - 1 ? '평가서 보기' : '다음 칸 ↓'}</button>` : ''}</div>`;
  };
  const blank = s => `<div class="cb-blank"><h2 tabindex="-1">${esc(s.ask)}</h2><div class="cb-picks">${s.options
      .map(o => `<button type="button" data-option="${esc(o.id)}" aria-pressed="${s.picked?.id === o.id}">${esc(o.label)}</button>`).join('')}</div></div>`;
  const episode = i => {
    const s = game.scene(i);
    const [time, place] = s.where.split(' · ');
    const [first, ...rest] = s.lines[0].text.split(/(?<=\.) /);
    return `<article class="cb-ep" data-ep="${i}" data-shape="${i % 4}"><h3>${esc(time)} <small>${esc(place)}</small></h3>
      <div class="cb-panel first">${art(SCENES[i].a, `${i}a`, s.where)}<p class="cb-note">${esc(first)}</p></div>
      <div class="cb-panel second">${art(SCENES[i].b, `${i}b`, s.art.alt)}<p class="cb-say">${esc(rest.join(' '))}</p></div>
      <div class="cb-last">${s.picked ? chosen(i, s) : blank(s)}</div></article>`;
  };
  const rail = () => {
    $('.cb-rail').setAttribute('aria-label', `${game.count}칸 가운데 ${game.step + 1}번째, ${game.remaining()}`);
    $('.cb-rail').style.setProperty('--at', (game.step + (game.scene().picked ? 1 : 0)) / game.count);
    $('.cb-no').textContent = `${game.step + 1}/${game.count}`;
  };
  const go = (target, lead = 8) => {
    const scroll = $('.cb-strip');
    scroll.scrollTo({ top: target.getBoundingClientRect().top - scroll.getBoundingClientRect().top + scroll.scrollTop - lead, behavior: game.still() ? 'auto' : 'smooth' });
  };
  const now = () => $(`[data-ep="${game.step}"]`);

  const strip = () => {
    box = game.mount(`<div class="cb-page"><header class="cb-bar"><button type="button" class="cb-mini" data-back>${game.step ? '앞 칸' : '표지'}</button><b class="cb-no"></b>${stillButton()}</header>
      <div class="cb-strip" tabindex="0" aria-label="웹툰. 아래로 내려 읽어요">${Array.from({ length: game.step + 1 }, (_, i) => episode(i)).join('')}</div>
      <div class="cb-rail" role="img"><i></i><b></b></div>
      <button type="button" class="cb-down" data-down>아래로 내려 읽기 ↓</button></div>`, '.cb-strip');
    $('.cb-strip').scrollTop = now().offsetTop - 8;
    if (!game.scene().picked) drawLater(now());
    else go(now().querySelector('.cb-last'), 40);
    wire();
    $('.cb-strip').onscroll = hint;
    on('[data-back]', () => (game.back() ? strip() : cover()));
    on('[data-still]', () => { game.setStill(!game.still()); strip(); });
    on('[data-down]', () => { // 다음 칸으로 한 칸씩
      const edge = $('.cb-strip').getBoundingClientRect().bottom;
      const below = [...now().querySelectorAll('.cb-panel, .cb-blank')].find(p => p.getBoundingClientRect().bottom > edge + 4);
      if (below) go(below, 14);
    });
  };
  const hint = () => {
    const scroll = $('.cb-strip')?.getBoundingClientRect();
    if (!scroll) return; // 평가서로 넘어간 뒤 늦게 온 스크롤 알림
    const last = now().querySelector('.cb-last').getBoundingClientRect();
    $('.cb-down').hidden = last.bottom < scroll.bottom + 24 || last.top < scroll.top + 60;
  };

  const wire = () => {
    rail();
    hint();
    on('[data-option]', b => {
      game.pick(b.dataset.option);
      const last = now().querySelector('.cb-last');
      last.innerHTML = chosen(game.step, game.scene());
      last.classList.add('fresh');
      drawLater(last);
      game.fresh();
      wire();
      go(last, 14);
      last.querySelector('[data-next]').focus({ preventScroll: true });
    });
    on('[data-next]', b => {
      if (game.next() === 'result') { result(); return; }
      b.remove();
      $('.cb-strip').insertAdjacentHTML('beforeend', episode(game.step));
      if (!game.scene().picked) drawLater(now());
      $('[data-back]').textContent = '앞 칸';
      game.fresh();
      wire();
      go(now());
      $('.cb-strip').focus({ preventScroll: true });
    });
    on('[data-erase]', b => {
      const i = Number(b.dataset.erase);
      if (i !== game.step) { // 지난 칸을 고치러 간다. 다른 답을 고르기 전에는 뒤 기록이 남아 있다
        game.goto(i);
        strip();
      }
      const last = now().querySelector('.cb-last');
      last.classList.remove('fresh');
      last.innerHTML = blank(game.scene());
      game.fresh();
      wire();
      go(last, 60);
      last.querySelector('h2').focus({ preventScroll: true });
    });
  };

  /* ── 근무평가서 ── */
  const rows = () => {
    const axes = game.picks.map((_, i) => game.scene(i).picked.axis);
    return Object.entries(game.work.results).map(([key, r]) => ({ key, name: r.title.split(' · ')[0], count: axes.filter(a => a === key).length }));
  };
  const result = () => {
    const r = game.result();
    const [kind, nick] = r.title.split(' · ');
    box = game.mount(`<div class="cb-sheet"><p class="cb-form">집사 근무평가서</p>
      <div class="cb-panel">${art(RESULTS[r.found.key], `r${r.found.key}`, r.art.alt)}</div>
      <h2 tabindex="-1"><small>${esc(kind)}</small>${esc(nick ?? '')}</h2><p class="cb-say">${esc(r.copy.replace(/[“”]/g, ''))}</p>
      <div class="cb-stamp" aria-hidden="true">${paw()}</div>
      <table><caption>여덟 칸의 근무 기록</caption><tbody>${rows().map(row => `<tr${row.key === r.found.key ? ' class="top"' : ''}><th scope="row">${esc(row.name)}</th><td aria-label="${row.count}번">${paw().repeat(row.count)}</td><td>${row.count}</td></tr>`).join('')}</tbody></table>
      ${r.epilogue.map(text => `<p>${esc(text)}</p>`).join('')}
      <h3>내 선택이 말해 준 것</h3><ul>${r.notes.map(text => `<li>${esc(text)}</li>`).join('')}</ul>
      <h3>현실에서 써 볼 한마디</h3><p class="cb-word">${esc(r.word)}</p>
      <div class="cb-tabs"><button type="button" data-share>공유하기</button><button type="button" data-save>평가서 저장</button><button type="button" data-restart>다시 하기</button><button type="button" data-exit>목록으로</button></div>
      <p class="cb-status" role="status"></p><textarea readonly hidden aria-label="공유 문구"></textarea><p class="cb-small">${esc(game.work.note)}</p></div>`, 'h2');
    drawLater(box);
    const status = text => { $('.cb-status').textContent = text; };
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
      try { await game.saveCard(await card(r)); status('평가서를 저장했어요.'); } catch { status('그림을 만들지 못했어요. 화면을 캡처해 주세요.'); }
    });
    on('[data-restart]', () => { game.restart(); cover(); });
    on('[data-exit]', game.exit);
  };

  /** 저장할 그림: 평가서 한 장 */
  const card = async r => {
    const piece = RESULTS[r.found.key];
    const image = new Image();
    image.src = `data:image/svg+xml,${encodeURIComponent(panel(piece.draw, { ...piece, id: 'card' }).replace('<svg ', `<svg width="920" height="${2.3 * piece.h}" `))}`;
    await image.decode();
    const canvas = document.createElement('canvas');
    canvas.width = 1080;
    canvas.height = 1350;
    const g = canvas.getContext('2d');
    g.fillStyle = '#fffdf8';
    g.fillRect(0, 0, 1080, 1350);
    g.strokeStyle = '#171411';
    g.lineWidth = 8;
    g.strokeRect(36, 36, 1008, 1278);
    g.lineWidth = 2;
    g.strokeRect(50, 50, 980, 1250);
    g.textAlign = 'center';
    const put = (text, y, size, limit, font = HAND) => {
      g.font = `700 ${size}px ${font}`;
      g.fillStyle = '#171411';
      wrap(t => g.measureText(t).width, text, 880).slice(0, limit).forEach((line, i) => g.fillText(line, 540, y + i * size * 1.35));
    };
    put('집사 근무평가서', 128, 52, 1);
    g.drawImage(image, 80, 170, 920, 2.3 * piece.h);
    put(r.title, 990, 58, 2);
    put(r.copy, 1130, 38, 2, 'system-ui, sans-serif');
    put('나는 쏠로싸피', 1268, 28, 1, 'system-ui, sans-serif');
    return canvas;
  };

  if (game.done) result();
  else cover();
}
