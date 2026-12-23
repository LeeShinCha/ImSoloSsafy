// 새 추천·새 매칭 표시(NEW). 무엇을 봤는지는 이 브라우저에만, 회원마다 따로 적어 둔다.
import { api, tokens } from './api.js';
import { esc, modal, closeModal } from './ui.js';

/** 이 브라우저에 회원마다 따로 적어 둘 때 쓰는 이름 */
export const memberKey = () => {
  try {
    return JSON.parse(atob(tokens.get().access.split('.')[1].replace(/-/g, '+').replace(/_/g, '/'))).sub ?? 'me';
  } catch {
    return 'me';
  }
};
const keyOf = kind => `solossafy.seen.${kind}.${memberKey()}`;
const read = kind => {
  try {
    return new Set(JSON.parse(localStorage.getItem(keyOf(kind))) ?? []);
  } catch {
    return new Set();
  }
};
const write = (kind, ids) => {
  try {
    localStorage.setItem(keyOf(kind), JSON.stringify([...ids].slice(-500)));
  } catch {
    // 저장소를 못 쓰면 다음에도 NEW로 보인다.
  }
};

export const badge = '<span class="new-badge">NEW</span>';
/** 아직 못 본 것만 골라 돌려주고, 본 것으로 적는다. */
export function takeNew(kind, ids) {
  const seen = read(kind);
  const fresh = new Set(ids.map(String).filter(id => !seen.has(id)));
  if (fresh.size) write(kind, [...seen, ...fresh]);
  return fresh;
}
const hasNew = (kind, ids) => {
  const seen = read(kind);
  return ids.some(id => !seen.has(String(id)));
};
export const markPopped = id => takeNew('popup', [id]);

const mark = (tab, on, place = '#siteNav') => {
  document.querySelectorAll(`${place} a[href="#${tab}"]`).forEach(link => {
    const old = link.querySelector('.new-badge');
    if (on && !old) link.insertAdjacentHTML('beforeend', badge);
    if (!on) old?.remove();
  });
};

let running = false;
/** 메뉴의 NEW를 고치고, 새로 생긴 매칭이 있으면 창을 띄운다. */
export async function refreshNews(couple = false) {
  if (running || !tokens.get()) return;
  running = true;
  try {
    const [feed, matches] = await Promise.all([
      couple ? { items: [] } : api.get('/recommendations?peek=true'),
      api.get('/matches'),
    ]);
    const newFeed = hasNew('feed', feed.items.map(p => p.user_id));
    const newMatches = hasNew('matches', matches.map(m => m.match_id));
    mark('feed', newFeed || newMatches);
    mark('feed', newFeed, '.matching-tabs');
    mark('matches', newMatches, '.matching-tabs');
    if (document.querySelector('dialog[open]') || document.querySelector('.gate-stage')) return;
    const fresh = takeNew('popup', matches.map(m => m.match_id));
    const newest = matches.find(m => fresh.has(String(m.match_id)));
    if (newest) showMatched(newest.partner.name, newest.match_id);
  } catch {
    // 소식 표시는 실패해도 화면을 막지 않는다.
  } finally {
    running = false;
  }
}

export function showMatched(name, matchId) {
  markPopped(matchId);
  modal(`<div class="eyebrow">✧ Matched</div><h2>${esc(name)}님과 매칭됐어요!</h2>
    <p>서로 관심을 보냈어요.</p>
    <div class="flex"><a class="btn primary" href="#match/${matchId}">프로필 보러 가기</a><button type="button" id="later">나중에</button></div>`);
  document.querySelector('#later').onclick = closeModal;
}
