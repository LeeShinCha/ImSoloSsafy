// 사내연애: 휴대폰 하나로 진행한다. 잠금 화면 → 메신저(답장을 골라 보낸다) ↔ 메신저 밖 장면(픽셀 아트, 눌러서 넘긴다) → 이름이 바뀐 대화방
import { wrap } from '../../card.js';
import { face, play, sceneName, sticker, stickerOf, still } from './pixel.js';
import { reply, sent } from './talk.js';

const WHO = { 지안: 'jian', 하준: 'hajun', 민서: 'minseo' };

export default function show(game) {
  const { esc } = game;
  const axis = i => game.scene(i).picked?.axis;
  const self = () => (game.view === 'M' ? 'hajun' : 'jian');
  let box;
  const $ = sel => box.querySelector(sel);
  const on = (sel, act) => box.querySelectorAll(sel).forEach(b => { b.onclick = e => (game.early() ? undefined : act(b, e)); });
  const faces = (root = box) => root.querySelectorAll('canvas[data-face]').forEach(c => face(c, c.dataset.face, c.dataset.mood));
  const stickers = (root = box) => root.querySelectorAll('canvas[data-sticker]').forEach(c => sticker(c, c.dataset.sticker));
  const faceHtml = (who, mood = 'calm') => `<canvas class="of-face" data-face="${who}" data-mood="${mood}" aria-hidden="true"></canvas>`;
  const stillButton = () => `<button type="button" class="of-still" data-still aria-pressed="${game.still()}">${game.still() ? '움직이기' : '멈추기'}</button>`;
  const onStill = again => on('[data-still]', () => { game.setStill(!game.still()); again(); });

  /* ── 잠금 화면 ── */
  const cover = () => {
    const { work } = game;
    box = game.mount(`<div class="of-phone of-lock"><canvas class="of-scene" role="img" aria-label="${esc(work.cover.alt)}"></canvas>
      <div class="of-lockbody"><p class="of-clock" aria-hidden="true">5:58</p><h2 tabindex="-1">${esc(work.title)}</h2>
        <div class="of-push"><b>팀 채널</b><p>${esc(work.teaser)}</p></div>
        <fieldset class="of-who"><legend>누구의 휴대폰을 열까요?</legend>${Object.entries(work.views)
          .map(([key, v]) => `<button type="button" data-view="${key}" aria-pressed="${game.view === key}">${faceHtml(key === 'M' ? 'hajun' : 'jian', game.view === key ? 'smile' : 'calm')}<span><strong>${esc(v.label)}</strong><small>${esc(v.about)}</small></span></button>`).join('')}</fieldset>
        <label class="of-name">대화명 <input maxlength="10" placeholder="나" value="${esc(game.name)}" autocomplete="off"></label>
        <button type="button" class="of-open" data-go>${game.begun ? `${game.step + 1}번째 알림부터 이어 보기` : '알림 열기'}</button>
        <div class="of-row">${game.begun ? '<button type="button" data-restart>처음부터</button>' : ''}<button type="button" data-exit>목록으로</button>${stillButton()}</div>
        <p class="of-small">${esc(work.length)} · ${esc(work.note)}</p></div></div>`, 'h2');
    play($('.of-scene'), 'cover', { view: game.view }, game.still());
    faces();
    onStill(cover);
    on('[data-view]', b => { game.setView(b.dataset.view); cover(); $(`[data-view="${game.view}"]`).focus({ preventScroll: true }); });
    const input = $('input');
    input.oninput = () => game.setName(input.value);
    input.onkeydown = e => { if (e.key === 'Enter' && !e.isComposing) scene(); };
    on('[data-go]', scene);
    on('[data-restart]', () => { game.restart(); scene(); });
    on('[data-exit]', game.exit);
  };

  const scene = () => (game.scene().channel === 'face' ? outside() : chat());
  const forward = () => (game.next() === 'result' ? result() : scene());
  const backward = () => (game.back() ? scene() : cover());

  /* ── 휴대폰 틀 ── */
  const timeOf = s => s.where.split(' · ').slice(1).join(' · ') || '메신저 밖';
  const roomName = channel => (channel === 'dm' ? game.partner : '팀 채널');
  const bar = (title, sub) => {
    const n = game.step + 1;
    return `<header class="of-bar"><button type="button" class="of-back" data-back aria-label="${game.step ? '이전 장면으로' : '처음 화면으로'}">‹</button>
      <div class="of-title"><strong>${esc(title)}</strong><small>${esc(sub)}</small></div>
      <button type="button" class="of-still" data-still aria-label="${game.still() ? '움직이기' : '움직임 멈추기'}">${game.still() ? '▶' : 'Ⅱ'}</button>
      <div class="of-charge" role="img" aria-label="${n}번째 장면, ${esc(game.remaining())}">${Array.from({ length: game.count }, (_, i) => `<i class="${i < game.step ? 'on' : i === game.step ? 'now' : ''}"></i>`).join('')}<b>${n}/${game.count}</b></div></header>`;
  };
  const rooms = channel => `<aside class="of-rooms" aria-hidden="true"><b>대화</b>${[['team', '# 팀 채널', '7명'], ['dm', game.partner, '개인 대화'], ['face', '메신저 밖', '퇴근길·탕비실']]
      .map(([key, name, sub]) => `<div class="${key === channel ? 'on' : ''}">${key === 'dm' ? faceHtml(WHO[game.partner]) : `<i>${key === 'team' ? '#' : '⌂'}</i>`}<span>${esc(name)}<small>${esc(sub)}</small></span></div>`).join('')}</aside>`;

  /* ── 말풍선 ── */
  const bubble = ({ side, name, text, mood, note, tag, extra }) => {
    if (side === 'story') return `<p class="of-sys">${esc(text)}</p>`;
    if (side === 'me') return `<div class="of-msg me">${tag ? `<em>${esc(tag)}</em>` : ''}<p>${esc(text)}</p><small>${esc(note ?? '읽음')}</small></div>`;
    return `<div class="of-msg">${faceHtml(WHO[name] ?? 'crowd', mood)}<b>${esc(name)}</b>${text ? `<p>${esc(text)}</p>` : ''}${extra ? `<canvas class="of-sticker" data-sticker="${extra}" aria-hidden="true"></canvas>` : ''}${note ? `<small>${esc(note)}</small>` : ''}</div>`;
  };
  const day = text => `<p class="of-day"><span>${esc(text)}</span></p>`;
  const opening = s => s.lines.map(l => bubble({ ...l, note: game.step === 0 || s.id.endsWith('-01') ? '읽음 7' : l.side === 'me' ? '읽음' : '' }));
  const mine = s => {
    const { text, tag, action } = sent(s.picked.label);
    return bubble(action ? { side: 'story', text: `${game.me}: ${text}` } : { side: 'me', text, tag });
  };
  const answers = s => {
    const extra = stickerOf(s.picked.id, game.view);
    const parts = reply(s.picked.reaction);
    const lastSaid = parts.findLastIndex(part => part.said);
    const items = parts.map((part, i) => bubble(part.said ? { side: 'you', name: game.partner, text: part.text, mood: { A: 'blush', B: 'smile', C: 'smile' }[s.picked.axis], extra: i === lastSaid ? extra : '' } : { side: 'story', text: part.text }));
    if (extra && lastSaid < 0) items.push(bubble({ side: 'you', name: game.partner, text: '', extra }));
    return items;
  };
  /** 지나온 대화. 이어 하거나 앞으로 돌아와도 그대로 남아 있다. */
  const past = () => Array.from({ length: game.step }, (_, i) => {
    const s = game.scene(i);
    return s.channel === 'face' ? day(`메신저 밖 · ${s.where}`) : [day(s.where), ...opening(s), mine(s), ...answers(s)].join('');
  }).join('');

  /** 하나씩 도착시킨다. 화면을 누르면 다음 것이 바로 온다. */
  const arrive = (items, done) => {
    const log = $('.of-log');
    let at = 0;
    let cancel = () => {};
    const down = () => { log.scrollTop = log.scrollHeight; };
    const put = () => {
      cancel();
      log.querySelector('.of-typing')?.remove();
      log.insertAdjacentHTML('beforeend', items[at]);
      const item = log.lastElementChild;
      item.classList.add('new');
      faces(item);
      stickers(item);
      at += 1;
      down();
      wait();
    };
    const wait = () => {
      if (at >= items.length) {
        box.onclick = null;
        done();
        down();
        return;
      }
      if (game.still()) { put(); return; }
      const talks = items[at].startsWith('<div class="of-msg">');
      if (talks) {
        log.insertAdjacentHTML('beforeend', '<div class="of-typing" aria-hidden="true"><i></i><i></i><i></i></div>');
        down();
      }
      cancel = game.later(put, talks ? 1000 : 750);
    };
    box.onclick = e => {
      if (e.target.closest('button') || game.early() || at >= items.length) return;
      put();
    };
    wait();
  };

  const countReads = () => { // 팀 채널에 잘못 간 말: 읽은 사람이 하나씩 늘어난다
    const small = $('.of-log .new small');
    if (!small || game.still()) return;
    const up = n => { small.textContent = `읽음 ${n}`; if (n < 7) game.later(() => up(n + 1), 170); };
    up(1);
  };

  /* ── 메신저 ── */
  const chat = () => {
    const s = game.scene();
    box = game.mount(`<div class="of-phone of-chat" data-channel="${s.channel}">${rooms(s.channel)}<div class="of-main">${bar(roomName(s.channel), timeOf(s))}
      <div class="of-log" role="log" aria-label="대화" tabindex="0">${past()}${day(s.where)}</div><div class="of-tray"></div></div></div>`, '.of-log');
    faces();
    stickers();
    $('.of-log').scrollTop = 1e6;
    on('[data-back]', backward);
    onStill(chat);
    if (s.picked) {
      $('.of-log').insertAdjacentHTML('beforeend', [...opening(s), mine(s), ...answers(s)].join(''));
      faces();
      stickers();
      $('.of-log').scrollTop = 1e6;
      sentTray();
      return;
    }
    waitTray();
    arrive(opening(s), compose);
    if (game.step === 0) game.later(countReads, 1050);
  };
  const waitTray = () => { $('.of-tray').innerHTML = '<p class="of-hint">화면을 누르면 다음 메시지가 바로 와요</p>'; };

  /** 답장 쓰기: 초안을 고르면 입력칸에 들어가고, 보내기를 눌러야 전송된다. */
  const compose = () => {
    const s = game.scene();
    let draft = s.picked;
    $('.of-tray').innerHTML = `<h2 tabindex="-1">${esc(s.ask)}</h2><div class="of-drafts">${s.options
        .map((o, i) => `<button type="button" data-option="${esc(o.id)}" aria-pressed="${draft?.id === o.id}" style="--n:${i}">${esc(o.label)}</button>`).join('')}</div>
      <div class="of-input"><p>${draft ? esc(draft.label) : '<span>보낼 답장을 골라 주세요</span>'}</p><button type="button" data-send ${draft ? '' : 'disabled'} aria-label="보내기">↑</button></div>`;
    game.fresh();
    $('.of-tray h2').focus({ preventScroll: true });
    on('[data-option]', b => {
      draft = s.options.find(o => o.id === b.dataset.option);
      box.querySelectorAll('[data-option]').forEach(o => o.setAttribute('aria-pressed', String(o === b)));
      $('.of-input p').textContent = draft.label;
      $('[data-send]').disabled = false;
      $('[data-send]').focus({ preventScroll: true });
    });
    on('[data-send]', () => {
      game.pick(draft.id);
      const now = game.scene();
      waitTray();
      game.fresh();
      $('.of-log').focus({ preventScroll: true });
      arrive([mine(now), ...answers(now)], sentTray);
    });
  };
  const sentTray = () => {
    const last = game.step === game.count - 1;
    $('.of-tray').innerHTML = `<div class="of-row"><button type="button" data-undo>전송 취소</button><button type="button" class="of-next" data-next>${last ? '결과 보기' : '다음 알림 열기'}</button></div>`;
    game.fresh();
    $('[data-next]').focus({ preventScroll: true });
    on('[data-next]', forward);
    on('[data-undo]', () => { // 이 장면의 보낸 말과 답장만 거둔다
      const s = game.scene();
      const log = $('.of-log');
      const drop = 1 + answers(s).length;
      for (let i = 0; i < drop; i += 1) log.lastElementChild.remove();
      compose();
      log.scrollTop = log.scrollHeight;
    });
  };

  /* ── 메신저 밖 ── */
  const outside = () => {
    const s = game.scene();
    const name = sceneName(game.step, axis(2));
    box = game.mount(`<div class="of-phone of-out">${bar(s.where.split(' · ')[0], timeOf(s))}<div class="of-stage"><canvas class="of-scene" role="img" aria-label="${esc(s.art.alt)}"></canvas>
      <div class="of-dialog" tabindex="-1"></div></div></div>`, '.of-dialog');
    const screen = play($('.of-scene'), name, { view: game.view, mood: s.picked?.axis ?? '' }, game.still());
    on('[data-back]', backward);
    onStill(outside);
    if (s.picked) after(s);
    else tell(s.lines, () => menu(screen));
  };

  /** 대화 상자에 한 마디씩. 누르면 글이 다 나오고, 한 번 더 누르면 다음 말로 넘어간다. */
  const tell = (lines, done, onEnd = '') => {
    const dialog = $('.of-dialog');
    let at = 0;
    let shown = 0;
    let cancel = () => {};
    const write = () => {
      const { name, text } = lines[at];
      dialog.innerHTML = `${name ? `<b class="of-speaker">${faceHtml(WHO[name] ?? self(), 'calm')}${esc(name)}</b>` : ''}<p aria-live="polite"><span class="of-sr">${esc(text)}</span><span aria-hidden="true" class="of-typed"></span><span aria-hidden="true" class="of-rest">${esc(text)}</span></p>
        <button type="button" class="of-tap" data-tap>${at === lines.length - 1 && onEnd ? onEnd : '▼ 눌러서 계속'}</button>`;
      faces(dialog);
      dialog.querySelector('button').focus({ preventScroll: true });
      shown = 0;
      type();
    };
    const type = () => {
      const { text } = lines[at];
      shown = game.still() ? text.length : shown + 1;
      dialog.querySelector('.of-typed').textContent = text.slice(0, shown);
      dialog.querySelector('.of-rest').textContent = text.slice(shown);
      if (shown < text.length) cancel = game.later(type, 32);
    };
    const tap = e => {
      if (game.early() || e.target.closest('[data-back], [data-still]')) return;
      const { text } = lines[at];
      if (shown < text.length) {
        cancel();
        shown = text.length;
        type();
        return;
      }
      at += 1;
      if (at < lines.length) write();
      else { box.onclick = null; done(); }
    };
    write();
    box.onclick = tap;
  };

  const menu = screen => {
    const s = game.scene();
    $('.of-dialog').innerHTML = `<h2 tabindex="-1">${esc(s.ask)}</h2><div class="of-menu">${s.options
        .map((o, i) => `<button type="button" data-option="${esc(o.id)}" aria-pressed="${s.picked?.id === o.id}" style="--n:${i}">${esc(o.label)}</button>`).join('')}</div>`;
    game.fresh();
    $('.of-dialog h2').focus({ preventScroll: true });
    $('.of-dialog').scrollIntoView({ block: 'nearest' });
    on('[data-option]', b => {
      const option = game.pick(b.dataset.option);
      screen.set({ mood: option.axis });
      game.fresh();
      tell([{ name: game.me, text: option.label }, { name: '', text: option.reaction }], () => after(game.scene()));
    });
  };
  const after = s => {
    const last = game.step === game.count - 1;
    $('.of-dialog').innerHTML = `<p class="of-said">${esc(s.picked.label)}</p><p>${esc(s.picked.reaction)}</p>
      <div class="of-row"><button type="button" data-undo>다르게 말하기</button><button type="button" class="of-next" data-next>${last ? '결과 보기' : '다음 장면'}</button></div>`;
    game.fresh();
    $('[data-next]').focus({ preventScroll: true });
    on('[data-next]', forward);
    on('[data-undo]', () => {
      const canvas = $('.of-scene');
      const fresh = canvas.cloneNode();
      canvas.replaceWith(fresh);
      menu(play(fresh, sceneName(game.step, axis(2)), { view: game.view, mood: '' }, game.still()));
    });
  };

  /* ── 결과: 이름이 바뀐 대화방 ── */
  const result = () => {
    const r = game.result();
    const name = `r${r.found.key}`;
    box = game.mount(`<div class="of-phone of-end"><canvas class="of-scene" role="img" aria-label="${esc(r.art.alt)}"></canvas>
      <div class="of-room"><p class="of-day"><span>대화방 이름이 바뀌었습니다</span></p><h2 tabindex="-1">${esc(r.title)}</h2>
        <p class="of-pin"><b>공지</b>${esc(r.copy)}</p>${r.epilogue.map(text => `<p class="of-sys">${esc(text)}</p>`).join('')}
        <h3>내가 보낸 말 다시 보기</h3>${r.notes.map(text => `<p class="of-note">${esc(text)}</p>`).join('')}
        <h3>현실에서 써 볼 한마디</h3><div class="of-input"><p>${esc(r.word.replace(/[“”]/g, ''))}</p><button type="button" data-copy aria-label="한마디 복사">복사</button></div>
        <button type="button" class="of-open" data-retry>${r.retryFrom + 1}번째 장면부터 다르게 보내기</button>
        <div class="of-row"><button type="button" data-share>공유하기</button><button type="button" data-save>결과 그림 저장</button><button type="button" data-restart>처음부터</button><button type="button" data-exit>목록으로</button>${stillButton()}</div>
        <p class="of-status" role="status"></p><textarea class="of-text" readonly hidden aria-label="복사할 글"></textarea><p class="of-small">${esc(game.work.note)}</p></div></div>`, 'h2');
    play($('.of-scene'), name, { view: game.view }, game.still());
    const status = text => { $('.of-status').textContent = text; };
    const manual = text => { const area = $('.of-text'); area.value = text; area.hidden = false; area.select(); status('아래 글을 복사해 주세요.'); };
    onStill(result);
    on('[data-copy]', async () => {
      try { await navigator.clipboard.writeText(r.word.replace(/[“”]/g, '')); status('한마디를 복사했어요.'); } catch { manual(r.word.replace(/[“”]/g, '')); }
    });
    on('[data-share]', async () => {
      const { how, text } = await game.share();
      if (how === 'copied') status('공유 문구를 복사했어요.');
      if (how === 'manual') manual(text);
    });
    on('[data-save]', async () => {
      try { await game.saveCard(card(r, name)); status('결과 그림을 저장했어요.'); } catch { status('그림을 만들지 못했어요. 화면을 캡처해 주세요.'); }
    });
    on('[data-retry]', () => { game.retry(); scene(); });
    on('[data-restart]', () => { game.restart(); cover(); });
    on('[data-exit]', game.exit);
  };

  /** 저장할 그림: 휴대폰 화면 모양. 이름은 넣지 않는다. */
  const card = (r, name) => {
    const canvas = document.createElement('canvas');
    canvas.width = 1080;
    canvas.height = 1350;
    const g = canvas.getContext('2d');
    g.fillStyle = '#15172e';
    g.fillRect(0, 0, 1080, 1350);
    g.imageSmoothingEnabled = false;
    g.drawImage(still(name, { view: game.view }), 60, 60, 960, 640);
    g.fillStyle = '#eef1fa';
    g.fillRect(60, 700, 960, 590);
    const put = (text, x, y, size, weight, color, width, limit) => {
      g.font = `${weight} ${size}px 'Malgun Gothic', 'Apple SD Gothic Neo', system-ui, sans-serif`;
      g.fillStyle = color;
      wrap(t => g.measureText(t).width, text, width).slice(0, limit).forEach((line, i) => g.fillText(line, x, y + i * size * 1.4));
    };
    put(game.work.title, 110, 780, 32, 400, '#5b6285', 860, 1);
    put(r.title, 110, 866, 64, 800, '#15172e', 860, 1);
    g.fillStyle = '#cdf564';
    g.beginPath();
    g.roundRect(110, 930, 860, 210, 36);
    g.fill();
    put(r.copy, 150, 1006, 38, 600, '#15172e', 780, 3);
    put('나는 쏠로싸피', 110, 1236, 30, 700, '#5a5fd0', 860, 1);
    return canvas;
  };

  if (game.done) result();
  else cover();
}
