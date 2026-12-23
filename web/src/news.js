// 새 추천·새 매칭 표시(NEW). 무엇을 봤는지는 이 브라우저에만, 회원마다 따로 적어 둔다.
import { api, tokens } from './api.js';
import { art, closeModal, esc, flower, modal } from './ui.js';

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

export const badge = '<span class="new-badge"><span class="sr-only">새로 왔어요</span></span>';
/** 아직 못 본 것만 골라 돌려주고, 본 것으로 적는다. */
export function takeNew(kind, ids) {
  const seen = read(kind);
  const fresh = new Set(ids.map(String).filter(id => !seen.has(id)));
  if (fresh.size) write(kind, [...seen, ...fresh]);
  return fresh;
}
/** 아직 못 본 것. 본 것으로 적지는 않는다. */
export function unseen(kind, ids) {
  const seen = read(kind);
  return new Set(ids.map(String).filter(id => !seen.has(id)));
}
const hasNew = (kind, ids) => unseen(kind, ids).size > 0;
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
    mark('feed', hasNew('feed', feed.items.map(p => p.user_id)));
    mark('matches', hasNew('matches', matches.map(m => m.match_id)));
    if (document.querySelector('dialog[open]') || document.querySelector('.gate-stage')) return;
    const fresh = takeNew('popup', matches.map(m => m.match_id));
    const newest = matches.find(m => fresh.has(String(m.match_id)));
    if (newest) showMatched(newest.partner.name, newest.match_id, art(newest.partner.love_character ?? undefined));
  } catch {
    // 소식 표시는 실패해도 화면을 막지 않는다.
  } finally {
    running = false;
  }
}

/** 매칭된 순간. 벚꽃이 피고 그 가운데에 상대의 얼굴이 나타난다. */
export function showMatched(name, matchId, face) {
  markPopped(matchId);
  modal(`<div class="matched"><div class="matched-art">${flower('bloom')}<img src="${esc(face)}" alt=""></div>
    <h2>${esc(name)}님과 매칭됐어요!</h2>
    <p>서로 관심을 보냈어요. 매칭 목록에서 상대 프로필을 보고, 원하면 연락 수단을 공유할 수 있어요.</p>
    <a class="btn love wide" href="#match/${matchId}">프로필 보러 가기</a><button type="button" id="later" class="quiet">나중에</button></div>`);
  document.querySelector('#later').onclick = closeModal;
}
