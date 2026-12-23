// 추천 맵: 추천 목록을 게임 지도처럼 보여 준다. 좋아하는 데이트마다 길이 나 있고, 고른 길에는 그 데이트를 좋아하는
// 추천인들이 서 있다. 추천 순서가 앞일수록 나와 가까이 선다. 좋아하는 데이트가 여럿이면 여러 곳에서 만난다.
// 목록 화면과 같은 API·같은 반응 처리(people.js)를 쓴다.
import { themeImage } from './theme.js';
import { artKey } from './avatars.js';
import { api } from './api.js';
import { characterName, esc, failed, loading } from './ui.js';
import { reactTo, showPerson } from './people.js';
import { DATE_STYLES, labelOf } from '../../app/src/labels.ts';

const MAX_PAGES = 3; // 한 번에 최대 60명
const small = matchMedia('(max-width: 650px)');
const still = matchMedia('(prefers-reduced-motion: reduce)');

// scene: 배경 그림과 어디를 크게 볼지. tint: 그 위에 얹는 빛
const REGIONS = [
  { styles: ['CAFE', 'STUDY'], name: '만남의 거리', icon: '☕', accent: '#d98a5b', scene: 'interior', focus: '30% 100%', zoom: 1.35, tint: '#ffb87040' },
  { styles: ['WALK', 'SPORTS'], name: '호수 산책로', icon: '🌿', accent: '#4fa88f', scene: 'exterior', focus: '88% 100%', zoom: 1.5, tint: '#7fe0c030' },
  { styles: ['MOVIE', 'SHOW'], name: '시계탑 극장가', icon: '🎬', accent: '#7d6bc4', scene: 'interior', focus: '100% 100%', zoom: 1.6, tint: '#3a2a8a5c' },
  { styles: ['GAME', 'HOME'], name: '아늑한 놀이방', icon: '🎮', accent: '#c9679a', scene: 'interior', focus: '0% 100%', zoom: 1.6, tint: '#ff8fc02e' },
  { styles: ['TRAVEL'], name: '여행 정류장', icon: '🧳', accent: '#4c8fc9', scene: 'exterior', focus: '10% 100%', zoom: 1.4, tint: '#8ecbff33' },
  { styles: [], name: '안개 골목', icon: '☁', accent: '#8f88a3', scene: 'exterior', focus: '50% 40%', zoom: 1.9, tint: '#d9d3ea8c' },
];
const FOG = REGIONS[REGIONS.length - 1];
const tastes = r => (r === FOG ? '취향을 적지 않은 사람' : r.styles.map(s => labelOf(DATE_STYLES, s)).join(' · '));
const livesIn = (p, r) => {
  const mine = REGIONS.filter(x => x.styles.some(s => p.date_styles?.includes(s)));
  return mine.length ? mine.includes(r) : r === FOG;
};
const peopleIn = r => people.filter(p => livesIn(p, r));

/** 표지판이 놓이는 곳 (가로 %, 세로 %). 길 끝도 같은 좌표를 쓴다. */
const SIGNS = [[10, 51], [26, 42], [42, 37], [58, 37], [74, 42], [90, 51]];
/** 사람이 서는 자리 (가로 %, 아래에서 %, 크기). 앞자리일수록 나와 가깝다. */
const SLOTS = [[35, 17, 1], [65, 17, 1], [19, 25, 0.88], [81, 25, 0.88], [42, 50, 0.7], [58, 50, 0.7], [27, 56, 0.62], [73, 56, 0.62]];
const SLOTS_SMALL = [[22, 24, 1], [78, 24, 1], [29, 50, 0.86], [71, 50, 0.86]];
const slots = () => (small.matches ? SLOTS_SMALL : SLOTS);

let people = [];
let me = { character: undefined, styles: [] };
let current = null; // 들어간 지역 (null = 갈림길)
let page = 0;

const face = p => themeImage(artKey(p.love_character ?? undefined), 'draggable="false"');

function sceneHtml(r) {
  return `<div class="map-scene" aria-hidden="true" style="--focus-at:${r?.focus ?? '50% 60%'};--zoom:${r?.zoom ?? 1};--tint:${r?.tint ?? 'transparent'}">${themeImage(r?.scene ?? 'exterior')}</div>`;
}

const playerHtml = () =>
  `<div class="player" role="img" aria-label="나"><span class="npc-tag"><b>나</b></span><span class="npc-body">${themeImage(artKey(me.character), 'draggable="false"')}</span><span class="npc-shadow"></span></div>`;

/** 갈림길: 데이트 취향마다 길과 표지판. 표지판에는 가장 잘 맞는 세 사람의 얼굴이 보인다. */
function hubHtml() {
  const roads = SIGNS.map(([x, y], i) => {
    const end = `${x * 10} ${(y + 6) * 5.6}`;
    return `<path class="road" d="M500 540Q${500 + (x * 10 - 500) * 0.35} ${(y + 6) * 5.6 + 70} ${end}" style="--accent:${REGIONS[i].accent}"/>`;
  }).join('');
  const signs = REGIONS.map((r, i) => {
    const here = peopleIn(r);
    const taste = r.styles.some(s => me.styles.includes(s));
    return `<button type="button" class="map-sign" data-region="${i}" style="left:${SIGNS[i][0]}%;top:${SIGNS[i][1]}%;--accent:${r.accent}" ${here.length ? '' : 'disabled'}
      aria-label="${esc(r.name)} (${esc(tastes(r))}) ${here.length}명${taste ? ', 나도 좋아하는 데이트' : ''}">${taste ? '<span class="map-mine">내 취향</span>' : ''}
      <span class="map-sign-icon" aria-hidden="true">${r.icon}</span><b>${esc(r.name)}</b><small>${esc(tastes(r))}</small>
      <span class="map-faces">${here.slice(0, 3).map(face).join('')}<em>${here.length ? `${here.length}명` : '비어 있어요'}</em></span></button>`;
  }).join('');
  return `${sceneHtml(null)}<svg class="map-roads" viewBox="0 0 1000 560" preserveAspectRatio="none" aria-hidden="true">${roads}</svg>
    <div class="map-title"><h3>인연의 갈림길</h3><p>함께하고 싶은 데이트를 골라 주세요</p></div>
    <div class="map-signs">${signs}</div>`;
}

function regionHtml(r) {
  const here = peopleIn(r);
  const spots = slots();
  const npcs = here
    .slice(page * spots.length, (page + 1) * spots.length)
    .map((p, i) => {
      const [left, bottom, size] = spots[i];
      const rank = people.indexOf(p) + 1;
      const hello = p.bio || p.reasons?.[0];
      return `<button type="button" class="npc" data-id="${esc(p.user_id)}" data-spot="${i}"
        style="left:${left}%;bottom:${bottom}%;--s:${size};z-index:${100 - i};--order:${i}"
        aria-label="${esc(p.name)}, 추천 ${rank}위${p.value_match_rate != null ? `, 가치관 일치율 ${p.value_match_rate}%` : ''}">
        ${hello ? `<span class="npc-bubble">${esc(hello)}</span>` : ''}
        <span class="npc-tag"><b>${esc(p.name)}</b>${p.value_match_rate != null ? `<small>${p.value_match_rate}%</small>` : ''}</span>
        <span class="npc-body">${face(p)}${p.love_character ? `<em>${characterName(p.love_character)}</em>` : ''}</span>
        <span class="npc-shadow"></span></button>`;
    })
    .join('');
  return `${sceneHtml(r)}
    <div class="map-title"><h3><span aria-hidden="true">${r.icon}</span> ${esc(r.name)}</h3><p>${esc(tastes(r))} · 가까이 있을수록 나와 잘 맞아요</p></div>
    ${npcs || '<p class="map-empty">이 길에는 이제 아무도 없어요.</p>'}`;
}

function toolsHtml() {
  const spots = slots().length;
  const total = current ? peopleIn(current).length : 0;
  const pages = Math.ceil(total / spots);
  return `<div class="map-tools">${current ? '<button type="button" id="toHub">↩ 갈림길로</button>' : ''}
    <a class="btn" href="#feed">☰ 목록으로 보기</a>${
      pages > 1 ? `<button type="button" id="nextPeople" class="primary">다음 사람들 ${page + 1}/${pages} ›</button>` : ''
    }</div>`;
}

const jumpHtml = () =>
  current
    ? `<nav class="map-jump" aria-label="다른 길로 바로 가기">${REGIONS.map((r, i) => {
        const count = peopleIn(r).length;
        return `<button type="button" data-region="${i}" ${current === r ? 'aria-current="true"' : ''} ${count ? '' : 'disabled'}
          style="--accent:${r.accent}" title="${esc(r.name)} ${count}명" aria-label="${esc(r.name)} ${count}명">${r.icon}</button>`;
      }).join('')}</nav>`
    : '';

function draw(app, entering = false) {
  app.innerHTML = `<div class="map-wrap"><div class="map-stage${entering ? ' enter' : ''}" style="--accent:${current?.accent ?? 'var(--focus)'}">
      ${current ? regionHtml(current) : hubHtml()}${playerHtml()}${jumpHtml()}${toolsHtml()}</div>
    <p class="muted map-help">${
      current
        ? '사람을 누르면 프로필을 보고 바로 관심을 보낼 수 있어요. 관심은 상대에게 알리지 않아요.'
        : '좋아하는 데이트가 여러 개인 사람은 여러 길에서 만날 수 있어요.'
    }</p></div>`;
  const map = app.querySelector('.map-stage');
  const player = map.querySelector('.player');
  let at = 'translate(0, 0)';
  const busy = () => map.getAttribute('aria-busy') === 'true';
  const onScreen = () => map.isConnected && location.hash === '#feed/map';
  /** 내가 무대의 (x%, 아래에서 y%)로 걸어간다. */
  const walk = async (x, y, scale) => {
    if (still.matches) return;
    map.setAttribute('aria-busy', 'true');
    const to = `translate(${((x - 50) / 100) * map.clientWidth}px, ${-(y / 100) * map.clientHeight}px) scale(${scale})`;
    await player.animate([{ transform: at }, { transform: to }], { duration: 420, easing: 'ease-in-out', fill: 'forwards' }).finished.catch(() => {});
    at = to;
    map.removeAttribute('aria-busy');
  };
  const go = async region => {
    if (busy()) return;
    if (!current && region && !small.matches) {
      const [x, y] = SIGNS[REGIONS.indexOf(region)];
      await walk(x, 100 - y - 22, 0.5);
    }
    if (!onScreen()) return;
    current = region;
    page = 0;
    draw(app, true);
    app.querySelector(region ? '.npc' : '.map-sign:enabled')?.focus({ preventScroll: true });
  };
  map.querySelectorAll('[data-region]').forEach(b => {
    b.onclick = () => go(REGIONS[Number(b.dataset.region)]);
  });
  const hub = map.querySelector('#toHub');
  if (hub) hub.onclick = () => go(null);
  const next = map.querySelector('#nextPeople');
  if (next) {
    next.onclick = () => {
      page = (page + 1) % Math.ceil(peopleIn(current).length / slots().length);
      draw(app);
      app.querySelector('#nextPeople')?.focus({ preventScroll: true });
    };
  }
  map.querySelectorAll('.npc').forEach(b => {
    b.onclick = async () => {
      if (busy()) return;
      const p = people.find(x => x.user_id === b.dataset.id);
      const [x, y, size] = slots()[Number(b.dataset.spot)];
      const side = x < 50 ? 1 : -1; // 가운데 쪽에서 다가간다
      await walk(x + side * (small.matches ? 17 : 9) * size, Math.max(0, y - 4), size * 0.9);
      if (!onScreen()) return;
      showPerson(
        p,
        () => {
          people = people.filter(q => q !== p);
          b.classList.add('gone');
          setTimeout(() => {
            if (!onScreen()) return;
            page = Math.min(page, Math.max(0, Math.ceil(peopleIn(current).length / slots().length) - 1));
            draw(app);
          }, 450);
        },
        kind => reactTo(p, kind),
      );
    };
  });
}

let watching;
export async function mapPage(app) {
  app.innerHTML = loading();
  try {
    const [first, love, profile] = await Promise.all([
      api.get('/recommendations'),
      api.get('/assessments/love-language/me').catch(() => []),
      api.get('/me/profile').catch(() => null),
    ]);
    let feed = first;
    people = [...feed.items];
    for (let i = 1; i < MAX_PAGES && feed.next_cursor; i++) {
      feed = await api.get(`/recommendations?cursor=${encodeURIComponent(feed.next_cursor)}`);
      people.push(...feed.items);
    }
    me = { character: love.find(r => r.perspective === 'RECEIVE')?.character, styles: profile?.date_styles ?? [] };
  } catch (e) {
    app.innerHTML = failed(e);
    return;
  }
  if (!people.length) {
    app.innerHTML = `<div class="box"><h2>아직 지도가 비어 있어요</h2><p>추천이 생기면 이곳에 인연들이 나타나요.</p><a class="btn" href="#feed">추천 목록으로</a></div>`;
    return;
  }
  current = null;
  page = 0;
  draw(app, true);
  // 화면 폭이 바뀌면 서는 자리 수도 바뀐다
  watching?.abort();
  watching = new AbortController();
  small.addEventListener(
    'change',
    () => {
      page = 0;
      if (app.isConnected && location.hash === '#feed/map') draw(app);
      else watching.abort();
    },
    { signal: watching.signal },
  );
}
