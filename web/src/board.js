import { api } from './api.js';
import { choiceArt } from './board-art.js';
import { readSticker, stickers, withSticker } from '../../app/src/screens/board/stickers.ts';
import { $, esc, failed, head, icon, loading } from './ui.js';

const BASE = '/board/daily-balance';
const COMMENTS = `${BASE}/comments`;
const dayFormat = new Intl.DateTimeFormat('ko-KR', { dateStyle: 'long', timeZone: 'Asia/Seoul' });
const dateLabel = day => dayFormat.format(new Date(`${day}T00:00:00+09:00`));

/** 두 답을 나란히 크게. 투표하면 비율이 숫자로 크게 보이고, 내가 고른 쪽만 분홍이다. */
function options(game, { illustrated = false } = {}) {
  const voting = !game.my_vote;
  const firstShare = game.total ? Math.round(game.options[0].votes * 100 / game.total) : 0;
  return `<div class="duel${illustrated ? ' duel-illustrated' : ''}">${game.options.map(option => {
    const picked = game.my_vote === option.idx;
    const art = illustrated ? choiceArt(option.label) : null;
    const image = art ? `<span class="duel-art" aria-hidden="true"><img src="/web/assets/${art.file}" class="${art.position}" alt="" draggable="false"></span>` : '';
    const side = `duel-side${art ? ' has-art' : ''}`;
    const caption = `<span class="duel-label">${illustrated ? `<small aria-hidden="true">${option.idx}번</small>` : ''}<strong>${esc(option.label)}</strong></span>`;
    if (voting) {
      return `<button type="button" class="${side}" data-vote="${option.idx}" aria-pressed="false">${image}${caption}</button>`;
    }
    const share = option.idx === 1 ? firstShare : 100 - firstShare;
    return `<div class="${side}${picked ? ' is-picked' : ''}">${image}${caption}
      <span class="duel-result"><b>${share}%</b><small>${option.votes}표${picked ? ' · 내 선택' : ''}</small></span>
    </div>`;
  }).join('')}</div>`;
}

async function demoSamples() {
  // 이 경로는 로컬 시연 서버에만 있다.
  try {
    const response = await fetch('/demo/board-samples', {
      signal: AbortSignal.timeout(3500),
    });
    return response.ok ? await response.json() : null;
  } catch {
    return null;
  }
}

const row = (href, title, note) => `<a href="${href}">${title}<small>${note}</small>${icon('next')}</a>`;

const lockedComments = () => `<p class="comments-locked">${icon('lock')}투표를 마치면 댓글이 열려요.</p>`;

const popularCommentsPreview = () => `<div class="popular-comments-preview">
  <div class="popular-comments-placeholder" aria-hidden="true">
    <span></span><span></span><span></span>
  </div>
  <p>${icon('lock')}투표하면 인기 댓글을 볼 수 있어요.</p>
</div>`;

const commentForm = `<form class="comment-form" data-comment-form>
  <label for="dailyCommentBody">익명 댓글 쓰기</label>
  <textarea id="dailyCommentBody" name="comment" maxlength="1000" rows="2" placeholder="왜 이 보기를 골랐나요?"></textarea>
  <fieldset class="sticker-picker" aria-label="멍냥콘">
    <button type="button" data-sticker-toggle aria-expanded="false" aria-controls="dailyStickers">
      <img src="${stickers[0].source}" alt="" width="30" height="30">멍냥콘
    </button>
    <button type="button" data-sticker-remove aria-label="멍냥콘 빼기" hidden></button>
    <div id="dailyStickers" hidden></div>
  </fieldset>
  <p class="muted" role="status" data-comment-feedback></p>
  <button class="primary" type="submit">등록</button>
</form><div data-comment-list></div>`;

const moreLink = (href, label) =>
  `<a class="side-link" href="${href}">${label}</a>`;

const getComments = (day, top = false) => api.get(`${COMMENTS}?day=${encodeURIComponent(day)}&top=${top}`);

function commentBody(body) {
  const { text, sticker } = readSticker(body);
  const image = sticker ? `<img class="comment-sticker" src="${sticker.source}" alt="멍냥콘 ${sticker.name}" loading="lazy">` : '';
  return (text ? `<span>${esc(text)}</span>` : '') + image;
}

function setupStickerPicker(form) {
  const picker = $('.sticker-picker', form);
  const toggle = $('[data-sticker-toggle]', picker);
  const remove = $('[data-sticker-remove]', picker);
  const grid = $('#dailyStickers', picker);
  let selected;

  function show(open) {
    toggle.setAttribute('aria-expanded', String(open));
    grid.hidden = !open;
    grid.innerHTML = open ? stickers.map((item, index) =>
      `<button type="button" data-sticker="${index}" aria-pressed="${item === selected}">
        <img src="${item.source}" alt="멍냥콘 ${item.name}">
      </button>`).join('') : '';
  }
  function select(item) {
    selected = item;
    remove.hidden = !item;
    remove.innerHTML = item ? `<img src="${item.source}" alt="${item.name}" width="68" height="68">빼기` : '';
    show(false);
  }
  toggle.onclick = () => {
    show(grid.hidden);
    if (!grid.hidden) picker.scrollIntoView({ block: 'nearest' });
  };
  remove.onclick = () => { select(undefined); toggle.focus(); };
  grid.onclick = event => {
    const button = event.target.closest('[data-sticker]');
    if (!button) return;
    select(stickers[Number(button.dataset.sticker)]);
    toggle.focus();
  };
  return {
    body: () => withSticker(form.elements.comment.value.trim(), selected),
    clear: () => select(undefined),
  };
}

/** 왼쪽 답을 고른 사람은 왼쪽, 오른쪽 답을 고른 사람은 오른쪽에서 말한다. */
function commentList(rows, game, { interactive = false } = {}) {
  if (!rows.length) return '<p class="muted">아직 댓글이 없어요.</p>';
  return `<ul class="duel-talk">${rows.map(row => {
    const place = row.recommend_rank ? `<b>추천 ${row.recommend_rank}위</b>` : '';
    const choice = game.options.find(option => option.idx === row.option);
    const side = choice?.idx === 2 ? 'from-right' : choice?.idx === 1 ? 'from-left' : '';
    const recommendation = interactive
      ? `<button type="button" class="recommend" aria-label="추천 ${row.recommend_count}" aria-pressed="${row.recommended}" data-recommend="${row.id}">${icon('heart')}<span>${row.recommend_count}</span></button>`
      : `<small>추천 ${row.recommend_count}</small>`;
    return `<li class="${side}">
      <div class="duel-talk-meta">
        ${place}${choice ? `<span class="duel-choice">${choice.idx}번</span>` : ''}
        <span>익명 ${row.alias_no}${choice ? ` · ${esc(choice.label)}` : ''}</span>
      </div>
      <p>${commentBody(row.body)}</p>
      ${recommendation}
    </li>`;
  }).join('')}</ul>`;
}

const categories = { FREE: '자유', LOVE: '연애', ADVICE: '고민상담', BALANCE: '밸런스게임' };

async function showRecentPosts(panel) {
  try {
    const rows = await api.get('/posts?limit=4');
    panel.innerHTML = rows.length ? rows.map(post =>
      `<a class="row" href="#board/posts/${post.id}">
        <span><strong>${esc(post.title)}</strong><small>${esc(categories[post.board] ?? '게시글')} · 댓글 ${post.comment_count}</small></span>${icon('next')}
      </a>`
    ).join('') : '<p class="muted">아직 게시글이 없어요.</p>';
  } catch (error) {
    panel.innerHTML = failed(error);
  }
}

export async function dailyBoardPage(app) {
  app.innerHTML = `<div class="board-home">
    <section aria-labelledby="boardGameTitle">
      <h1 id="boardGameTitle">오늘의 밸런스 게임</h1>
      <p class="muted" data-game-date></p>
      <div data-game-options>${loading()}</div>
      <p class="muted" role="status" data-game-status></p>
      <section class="popular-comments" aria-labelledby="boardCommentsTitle">
        <div class="board-title"><h2 id="boardCommentsTitle">인기 댓글</h2><a class="popular-comments-more" href="#board/comments" aria-label="인기 댓글 더보기">더보기</a></div>
        <div data-game-comments>${loading()}</div>
      </section>
    </section>
    <section aria-labelledby="boardPostsTitle">
      <div class="board-title"><h2 id="boardPostsTitle">익명 게시판</h2>${moreLink('#board/posts', '게시글 더보기')}</div>
      <div data-recent-posts>${loading()}</div>
      <nav class="menu" aria-label="둘러보기">
        ${row('#board/history', '밸런스게임', '지난 밸런스게임')}
        ${row('#play', '연애 테스트', '나의 연애 성향')}
        ${row('#ssagaeting', '싸개팅', '싸피생 소개팅')}
      </nav>
    </section>
  </div>`;
  void showRecentPosts($('[data-recent-posts]', app));
  const gameDate = $('[data-game-date]', app);
  const gameOptions = $('[data-game-options]', app);
  const status = $('[data-game-status]', app);
  const comments = $('[data-game-comments]', app);
  let game;
  let selected = null;
  let submitting = false;
  async function showGame(updatedGame) {
    if (!comments.isConnected) return;
    game = updatedGame;
    selected = null;
    gameDate.textContent = `${dateLabel(game.day)} · 밤 12시 마감 (한국 시간)`;
    gameOptions.innerHTML = options(game, { illustrated: true });
    status.textContent = game.my_vote
      ? `총 ${game.total}표 · 댓글이 열렸어요.`
      : '보기를 고른 뒤 같은 보기를 한 번 더 눌러 투표를 확정하세요.';
    if (!game.my_vote) {
      comments.innerHTML = popularCommentsPreview();
      return;
    }
    comments.innerHTML = loading();
    try {
      const rows = await getComments(updatedGame.day, true);
      if (comments.isConnected) comments.innerHTML = commentList(rows.slice(0, 3), updatedGame);
    } catch (error) {
      if (comments.isConnected) comments.innerHTML = failed(error);
    }
  }

  try {
    await showGame(await api.get(BASE));
  } catch (error) {
    gameOptions.innerHTML = failed(error);
    comments.innerHTML = '';
    return;
  }

  gameOptions.addEventListener('click', async event => {
    const button = event.target.closest('[data-vote]');
    if (!button || submitting || game.my_vote) return;
    const vote = Number(button.dataset.vote);
    if (selected !== vote) {
      selected = vote;
      for (const option of gameOptions.querySelectorAll('[data-vote]')) {
        const active = option === button;
        option.setAttribute('aria-pressed', String(active));
      }
      status.textContent = `${vote}번을 한 번 더 누르면 투표가 확정돼요.`;
      return;
    }
    submitting = true;
    status.textContent = '투표를 저장하고 있어요.';
    try {
      await showGame(await api.post(BASE, { day: game.day, option: vote }));
    } catch (error) {
      if (['ALREADY_VOTED', 'DAILY_EXPIRED'].includes(error.code)) {
        try {
          await showGame(await api.get(BASE));
        } catch (reloadError) {
          status.textContent = reloadError.message;
        }
      } else {
        status.textContent = error.message;
      }
    } finally {
      submitting = false;
    }
  });
}

export async function dailyCommentsPage(app) {
  app.innerHTML = `<section class="narrow">
    ${head('밸런스 게임 댓글', ['#board', '게시판으로'])}
    <div data-full-comments>${loading()}</div>
  </section>`;
  const panel = $('[data-full-comments]', app);
  try {
    const game = await api.get(BASE);
    if (!game.my_vote) {
      panel.innerHTML = `${lockedComments()}<p><a class="btn primary" href="#board">투표하러 가기</a></p>`;
      return;
    }
    const rows = await getComments(game.day);
    panel.innerHTML = `${options(game)}${commentForm}`;
    const list = $('[data-comment-list]', panel);
    const feedback = $('[data-comment-feedback]', panel);
    const renderRows = items => { list.innerHTML = commentList(items, game, { interactive: true }); };
    renderRows(rows);

    const form = $('[data-comment-form]', panel);
    const picker = setupStickerPicker(form);
    form.addEventListener('submit', async event => {
      event.preventDefault();
      const text = form.elements.comment;
      const button = $('button[type="submit"]', form);
      const body = picker.body();
      if (button.disabled) return;
      if (!body) {
        feedback.textContent = '댓글을 입력하거나 멍냥콘을 골라 주세요.';
        return;
      }
      if ([...body].length > 1000) {
        feedback.textContent = '멍냥콘을 포함해 1000자까지 쓸 수 있어요.';
        return;
      }
      button.disabled = true;
      $('.sticker-picker', form).disabled = true;
      text.readOnly = true;
      feedback.textContent = '댓글을 확인하고 있어요.';
      try {
        renderRows(await api.post(COMMENTS, { day: game.day, body }));
        text.value = '';
        picker.clear();
        feedback.textContent = '댓글을 등록했어요.';
      } catch (error) {
        feedback.textContent = error.message;
      } finally {
        button.disabled = false;
        $('.sticker-picker', form).disabled = false;
        text.readOnly = false;
        if (form.isConnected) text.focus();
      }
    });

    let recommending = false;
    list.addEventListener('click', async event => {
      const button = event.target.closest('[data-recommend]');
      if (!button || recommending) return;
      recommending = true;
      button.disabled = true;
      const id = Number(button.dataset.recommend);
      try {
        renderRows(await api.put(`${COMMENTS}/${id}/recommend`, {
          day: game.day, on: button.getAttribute('aria-pressed') !== 'true',
        }));
        $(`[data-recommend="${id}"]`, list)?.focus();
      } catch (error) {
        feedback.textContent = error.message;
      } finally {
        recommending = false;
        button.disabled = false;
      }
    });
  } catch (error) {
    panel.innerHTML = failed(error);
  }
}

export async function dailyHistoryPage(app) {
  app.innerHTML = `<section class="narrow">
    ${head('지난 밸런스 게임', ['#board', '오늘의 밸런스 게임'])}
    <div data-game-history>${loading()}</div>
  </section>`;
  const panel = $('[data-game-history]', app);
  try {
    const [actual, demo] = await Promise.all([api.get(`${BASE}/history`), demoSamples()]);
    const byDay = new Map([...(demo?.history ?? []), ...actual].map(game => [game.day, game]));
    const games = [...byDay.values()].sort((a, b) => b.day.localeCompare(a.day)).slice(0, 3);
    panel.innerHTML = games.length ? games.map(game => `<section class="past-duel">
      <small>${dateLabel(game.day)}</small>
      <div class="duel small">${game.options.map(option => `<div class="duel-side"><strong>${esc(option.label)}</strong></div>`).join('')}</div>
    </section>`).join('') : '<p class="muted">아직 지난 밸런스 게임이 없어요.</p>';
  } catch (error) {
    panel.innerHTML = failed(error);
  }
}
