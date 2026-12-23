import { api } from './api.js';
import { $, esc, failed, head, loading } from './ui.js';

import { choiceArt } from './board-art.js';

const BASE = '/board/daily-balance';
const COMMENTS = `${BASE}/comments`;
const dayFormat = new Intl.DateTimeFormat('ko-KR', { dateStyle: 'long', timeZone: 'Asia/Seoul' });
const dateLabel = day => dayFormat.format(new Date(`${day}T00:00:00+09:00`));

function options(game) {
  const voting = !game.my_vote;
  const firstShare = game.total ? Math.round(game.options[0].votes * 100 / game.total) : 0;
  return `<div class="board-options">${game.options.map(option => {
    const picked = game.my_vote === option.idx;
    const tag = voting ? 'button' : 'div';
    const attrs = voting ? `type="button" data-vote="${option.idx}" aria-pressed="${picked}"` : '';
    const share = option.idx === 1 ? firstShare : 100 - firstShare;
    const result = voting ? '' : `<span class="board-option-result">
      <span class="board-option-percent">${share}%</span>
      <small>${option.votes}표</small>
    </span>`;
    const art = choiceArt(option.label);
    const illustration = art ? `<span class="board-option-art" aria-hidden="true">
      <img src="assets/${art.file}" class="${art.position}" alt="" decoding="async">
    </span>` : '';
    return `<${tag} class="board-option${art ? ' has-art' : ''}${picked ? ' is-picked' : ''}" ${attrs}>
      ${illustration}
      <span class="board-option-caption">
        <small>${option.idx}번${picked && game.my_vote ? ' · 내 선택' : ''}</small>
        <strong>${esc(option.label)}</strong>${result}
      </span>
    </${tag}>`;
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

function featureLink({ href, title, subtitle, art, kind }) {
  return `<a class="board-shortlink board-feature board-feature--${kind}" href="${href}">
    <img class="board-feature-art" src="assets/${art}" width="1200" height="800" alt="" decoding="async">
    <span class="board-feature-copy">
      <strong>${esc(title)}</strong>
      <small>${esc(subtitle)}</small>
    </span>
    <span class="board-feature-arrow" aria-hidden="true">↗</span>
  </a>`;
}

const historyBanner = featureLink({
  href: '#board/history',
  title: '밸런스게임',
  subtitle: '지난 밸런스게임 더보기',
  art: 'balance-history-banner.webp',
  kind: 'history',
});

const quizBanner = featureLink({
  href: '#play',
  title: '연애 테스트',
  subtitle: '나의 연애 성향 확인하기',
  art: 'love-test-board-banner.webp',
  kind: 'quiz',
});

const ssagaetingBanner = featureLink({
  href: '#ssagaeting',
  title: '싸개팅',
  subtitle: '싸피생들의 소개팅 서비스',
  art: 'ssagaeting-banner.webp',
  kind: 'date',
});

function lockedComments() {
  return `<div class="board-comment-lock">
    <div class="board-comment-preview" aria-hidden="true">
      ${'<div><i></i><span><i></i><i></i></span></div>'.repeat(3)}
    </div>
    <p>투표를 마치면 댓글이 열려요.</p>
  </div>`;
}

const commentForm = `<form class="board-comment-form" data-comment-form>
  <label for="dailyCommentBody">익명 댓글 쓰기</label>
  <textarea id="dailyCommentBody" name="comment" maxlength="1000" rows="2" required placeholder="왜 이 보기를 골랐나요?"></textarea>
  <p class="board-comment-feedback" role="status" data-comment-feedback></p>
  <button class="btn primary" type="submit">등록</button>
</form><div data-comment-list></div>`;

const moreLink = (href, label) =>
  `<a class="board-more" href="${href}" target="_blank" rel="noopener">${label} <span aria-hidden="true">↗</span></a>`;

const getComments = (day, top = false) => api.get(`${COMMENTS}?day=${encodeURIComponent(day)}&top=${top}`);

function commentList(rows, game, { interactive = false } = {}) {
  if (!rows.length) return '<p class="board-status">아직 댓글이 없어요.</p>';
  return `<ul class="board-comment-list">${rows.map(row => {
    const medal = ['🥇', '🥈', '🥉'][row.recommend_rank - 1];
    const place = medal ? `<span class="board-comment-rank" role="img" aria-label="${row.recommend_rank}등">${medal}</span>` : '';
    const choice = game.options.find(option => option.idx === row.option);
    const tag = choice ? `<span class="board-comment-choice board-comment-choice--${choice.idx}" title="${esc(choice.label)}">${choice.idx}번 선택</span>` : '';
    const recommendation = interactive
      ? `<button type="button" class="board-recommend" aria-pressed="${row.recommended}" data-recommend="${row.id}">추천 <span>${row.recommend_count}</span></button>`
      : `<small class="board-comment-count">추천 ${row.recommend_count}</small>`;
    return `<li>
      <div class="board-comment-byline">${place}<strong>익명 ${row.alias_no}</strong>${tag}${recommendation}</div>
      <p>${esc(row.body)}</p>
    </li>`;
  }).join('')}</ul>`;
}

const categories = { FREE: '자유', LOVE: '연애', ADVICE: '고민상담', BALANCE: '밸런스게임' };

async function showRecentPosts(panel) {
  try {
    const rows = await api.get('/posts?limit=4');
    panel.innerHTML = rows.length ? `<ul class="board-post-list">${rows.map(post =>
      `<li><a href="#board/posts/${post.id}">
        <small>${esc(categories[post.board] ?? '게시글')}</small>
        <strong>${esc(post.title)}</strong><small aria-label="댓글 ${post.comment_count}개">${post.comment_count}</small>
      </a></li>`
    ).join('')}</ul>` : '<p class="board-status">아직 게시글이 없어요.</p>';
  } catch (error) {
    panel.innerHTML = failed(error);
  }
}

export async function dailyBoardPage(app) {
  app.innerHTML = `<div class="board-daily">
    <section class="board-game" aria-labelledby="boardGameTitle">
      <div class="board-game-heading"><h1 id="boardGameTitle">오늘의 밸런스 게임</h1><small data-game-date></small></div>
      <div data-game-options>${loading()}</div>
      <p class="board-status" role="status" data-game-status></p>
    </section>
    <div class="board-below">
      <div class="board-content">
        <section class="board-comments board-comments-preview" aria-labelledby="boardCommentsTitle">
          <div class="board-panel-title"><h2 id="boardCommentsTitle">추천 댓글</h2>${moreLink('#board/comments', '댓글 더보기')}</div>
          <div data-game-comments>${lockedComments()}</div>
        </section>
        <section class="board-posts-preview" aria-labelledby="boardPostsTitle">
          <div class="board-panel-title"><h2 id="boardPostsTitle">익명 게시판 글</h2>${moreLink('#board/posts', '게시글 더보기')}</div>
          <div data-recent-posts>${loading()}</div>
        </section>
      </div>
      <div class="board-shortcuts" aria-label="둘러보기">
        ${historyBanner}
        ${quizBanner}
        ${ssagaetingBanner}
      </div>
    </div>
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
    let commentMarkup = lockedComments();
    if (updatedGame.my_vote) {
      try {
        const rows = await getComments(updatedGame.day, true);
        commentMarkup = commentList(rows.slice(0, 3), updatedGame);
      } catch (error) {
        commentMarkup = failed(error);
      }
    }
    if (!app.isConnected) return;
    game = updatedGame;
    selected = null;
    gameDate.textContent = `${dateLabel(game.day)} · 밤 12시 마감 (한국 시간)`;
    gameOptions.innerHTML = options(game);
    comments.innerHTML = game.my_vote ? `<div class="board-comment-reveal">${commentMarkup}</div>` : commentMarkup;
    status.textContent = game.my_vote
      ? `총 ${game.total}표 · 댓글이 열렸어요.`
      : '보기를 고른 뒤 같은 보기를 한 번 더 눌러 투표를 확정하세요.';
  }

  try {
    await showGame(await api.get(BASE));
  } catch (error) {
    gameOptions.innerHTML = failed(error);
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
        option.classList.toggle('is-picked', active);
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
  app.innerHTML = `<section class="board-daily">
    ${head('오늘의 밸런스 게임', '댓글', '<a href="#board">익명게시판으로</a>')}
    <div class="board-comments board-comments-full" data-full-comments>${loading()}</div>
  </section>`;
  const panel = $('[data-full-comments]', app);
  try {
    const game = await api.get(BASE);
    if (!game.my_vote) {
      panel.innerHTML = `${lockedComments()}<p><a class="btn" href="#board">투표하러 가기</a></p>`;
      return;
    }
    const rows = await getComments(game.day);
    panel.innerHTML = commentForm;
    const list = $('[data-comment-list]', panel);
    const feedback = $('[data-comment-feedback]', panel);
    const renderRows = items => { list.innerHTML = commentList(items, game, { interactive: true }); };
    renderRows(rows);

    const form = $('[data-comment-form]', panel);
    form.addEventListener('submit', async event => {
      event.preventDefault();
      const text = form.elements.comment;
      const button = $('button[type="submit"]', form);
      const body = text.value.trim();
      if (button.disabled) return;
      if (!body) {
        feedback.textContent = '댓글을 입력해 주세요.';
        return;
      }
      button.disabled = true;
      text.readOnly = true;
      feedback.textContent = '댓글을 확인하고 있어요.';
      try {
        renderRows(await api.post(COMMENTS, { day: game.day, body }));
        text.value = '';
        feedback.textContent = '댓글을 등록했어요.';
      } catch (error) {
        feedback.textContent = error.message;
      } finally {
        button.disabled = false;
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
  app.innerHTML = `<section class="board-daily">
    ${head('마감된 투표', '지난 밸런스 게임', '<a href="#board">오늘의 밸런스 게임</a>')}
    <div data-game-history>${loading()}</div>
  </section>`;
  const panel = $('[data-game-history]', app);
  try {
    const [actual, demo] = await Promise.all([api.get(`${BASE}/history`), demoSamples()]);
    const byDay = new Map([...(demo?.history ?? []), ...actual].map(game => [game.day, game]));
    const games = [...byDay.values()].sort((a, b) => b.day.localeCompare(a.day)).slice(0, 3);
    panel.innerHTML = games.length ? `<ul class="board-history">${games.map(game =>
      `<li class="board-history-item">${esc(game.options[0].label)} <strong>VS</strong> ${esc(game.options[1].label)}</li>`
    ).join('')}</ul>` : '<p class="box">아직 지난 밸런스 게임이 없어요.</p>';
  } catch (error) {
    panel.innerHTML = failed(error);
  }
}
