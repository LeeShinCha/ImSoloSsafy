// 추천 맵: 추천 목록을 동네 지도로 보여 준다. 좋아하는 데이트마다 장소가 있고, 장소에 들어가면 그 데이트를 좋아하는
// 추천인들이 있다. 추천 순서가 앞일수록 나와 가까이 있다. 좋아하는 데이트가 여럿이면 여러 곳에서 만난다.
// 목록 화면과 같은 API·같은 반응 처리(people.js)를 쓴다.
import { api } from './api.js';
import { art, empty, esc, failed, head, icon, loading, sideLink } from './ui.js';
import { cover, reactTo, showPerson } from './people.js';
import { DATE_STYLES, labelOf } from '../../app/src/labels.ts';

const MAX_PAGES = 3; // 한 번에 최대 60명
const small = matchMedia('(max-width: 650px)');
const still = matchMedia('(prefers-reduced-motion: reduce)');

const REGIONS = [
  { styles: ['CAFE', 'STUDY'], name: '만남의 거리', icon: 'cup' },
  { styles: ['WALK', 'SPORTS'], name: '호수 산책로', icon: 'walk' },
  { styles: ['MOVIE', 'SHOW'], name: '시계탑 극장가', icon: 'film' },
  { styles: ['GAME', 'HOME'], name: '아늑한 놀이방', icon: 'sofa' },
  { styles: ['TRAVEL'], name: '여행 정류장', icon: 'bag' },
  { styles: [], name: '안개 골목', icon: 'quiet' },
];
const FOG = REGIONS[REGIONS.length - 1];
const tastes = r => (r === FOG ? '취향을 적지 않은 사람' : r.styles.map(s => labelOf(DATE_STYLES, s)).join(' · '));
const livesIn = (p, r) => {
  const mine = REGIONS.filter(x => x.styles.some(s => p.date_styles?.includes(s)));
  return mine.length ? mine.includes(r) : r === FOG;
};
const peopleIn = r => people.filter(p => livesIn(p, r));

/** 장소가 놓이는 곳 (가로 %, 세로 %). 들어가면 지도도 이 자리를 크게 본다. */
const SIGNS = [[17, 24], [15, 69], [46, 21], [81, 24], [85, 68], [57, 55]];
const SIGNS_SMALL = [[27, 13], [26, 43], [74, 21], [74, 51], [27, 73], [75, 80]];
const signs = () => (small.matches ? SIGNS_SMALL : SIGNS);
/** 사람이 서는 자리 (가로 %, 아래에서 %, 크기). 앞자리일수록 나와 가깝다. */
const SLOTS = [[35, 15, 1], [65, 15, 1], [18, 24, 0.9], [82, 24, 0.9], [41, 56, 0.76], [59, 56, 0.76], [25, 60, 0.68], [75, 60, 0.68]];
const SLOTS_SMALL = [[22, 20, 1], [78, 20, 1], [28, 59, 0.86], [72, 59, 0.86]];
const slots = () => (small.matches ? SLOTS_SMALL : SLOTS);

let people = [];
let me = { face: undefined, styles: [] };
let current = null; // 들어간 지역 (null = 갈림길)
let page = 0;

const faceHtml = src => `<img src="${esc(src)}" alt="" draggable="false">`;
const face = p => faceHtml(cover(p));

// 동네 지도 그림: 길, 물길, 공원, 벚나무
const TREES = [[470, 96], [527, 138], [462, 196], [532, 236], [470, 420], [534, 462], [468, 520], [530, 566], [640, 366], [700, 262], [812, 176], [905, 96], [96, 420], [170, 366], [60, 520], [196, 560]];
const ground = `<svg viewBox="0 0 1000 620" preserveAspectRatio="xMidYMid slice"><rect width="1000" height="620" fill="#eceff0"/>
  <path fill="#d3eadb" d="M-20 340c130-50 270-10 280 100S130 640-20 640zM620-20h230c20 90-40 150-130 160S600 70 620-20zM880 470c70-30 140-10 140-10v180H820c-10-90 10-150 60-170z"/>
  <path fill="none" stroke="#c9e0f1" stroke-width="58" d="M1040 60C880 110 850 230 720 290S540 440 590 660"/>
  <g fill="#e0e4e6"><rect x="40" y="40" width="92" height="66" rx="10"/><rect x="40" y="126" width="92" height="80" rx="10"/><rect x="200" y="30" width="110" height="70" rx="10"/><rect x="330" y="30" width="104" height="96" rx="10"/><rect x="214" y="120" width="96" height="90" rx="10"/><rect x="330" y="146" width="104" height="76" rx="10"/>
  <rect x="300" y="330" width="130" height="80" rx="10"/><rect x="300" y="430" width="60" height="120" rx="10"/><rect x="380" y="430" width="60" height="120" rx="10"/><rect x="650" y="430" width="96" height="70" rx="10"/><rect x="650" y="520" width="96" height="70" rx="10"/><rect x="830" y="230" width="120" height="96" rx="10"/><rect x="560" y="170" width="90" height="80" rx="10"/></g>
  <g fill="none" stroke="#fff" stroke-linecap="round"><path stroke-width="26" d="M500 640V330c0-80-4-220 0-350M-20 262c190-20 380 10 520 62s360 70 540 40"/><path stroke-width="16" d="M160-20c10 130 40 190 110 300s30 250 20 360M780-20c-30 150 40 260 20 380s-20 200-20 280M500 130c110-30 190 10 290 0M290 420h210"/></g>
  <g>${TREES.map(([x, y], i) => `<circle cx="${x}" cy="${y}" r="${11 + (i % 3) * 3}" fill="${i % 2 ? '#ffc4d4' : '#ffd8e2'}"/>`).join('')}</g></svg>`;
const sceneHtml = r => {
  const [x, y] = r ? signs()[REGIONS.indexOf(r)] : [50, 50];
  return `<div class="map-scene${r ? ' near' : ''}" style="--x:${x}%;--y:${y}%" aria-hidden="true">${ground}</div>`;
};

const playerHtml = () => `<div class="player" role="img" aria-label="나"><span class="npc-face">${faceHtml(me.face)}</span><b>나</b></div>`;

/** 지도 전체: 데이트 취향마다 장소가 있고, 가장 잘 맞는 세 사람의 얼굴이 보인다. */
function hubHtml() {
  return `${sceneHtml(null)}${REGIONS.map((r, i) => {
    const here = peopleIn(r);
    const taste = r.styles.some(s => me.styles.includes(s));
    const [x, y] = signs()[i];
    return `<button type="button" class="map-sign${taste ? ' mine' : ''}" data-region="${i}" style="left:${x}%;top:${y}%" ${here.length ? '' : 'disabled'}
      aria-label="${esc(r.name)} (${esc(tastes(r))}) ${here.length}명${taste ? ', 나도 좋아하는 데이트' : ''}">
      <span class="map-faces">${here.slice(0, 3).map(face).join('')}${here.length > 3 ? `<em>+${here.length - 3}</em>` : ''}${here.length ? '' : icon(r.icon)}</span>
      <b>${here.length ? icon(r.icon) : ''}${esc(r.name)}</b><small>${here.length ? esc(tastes(r)) : '비어 있어요'}</small></button>`;
  }).join('')}`;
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
        ${hello ? `<span class="npc-bubble">${esc(hello)}</span>` : ''}<span class="npc-face">${face(p)}</span>
        <b>${esc(p.name)}</b>${p.value_match_rate != null ? `<small>${p.value_match_rate}%</small>` : ''}</button>`;
    })
    .join('');
  return `${sceneHtml(r)}${npcs || '<p class="map-empty">여기에는 이제 아무도 없어요.</p>'}`;
}

function toolsHtml() {
  const pages = Math.ceil(peopleIn(current).length / slots().length);
  return `<div class="map-tools"><nav class="map-jump" aria-label="다른 장소로 바로 가기">${REGIONS.map((r, i) => {
    const count = peopleIn(r).length;
    return count ? `<button type="button" data-region="${i}" ${current === r ? 'aria-current="true"' : ''} aria-label="${esc(r.name)} ${count}명">${icon(r.icon)}${esc(r.name)} <small>${count}</small></button>` : '';
  }).join('')}</nav>${pages > 1 ? `<button type="button" id="nextPeople" class="primary">다음 사람들 ${page + 1}/${pages}</button>` : ''}</div>`;
}

const mapHead = () =>
  current
    ? `<div class="sectionhead"><button type="button" class="back-link" id="toHub" aria-label="맵으로" title="맵으로">${icon('back')}</button><h1>${esc(current.name)} <small>${esc(tastes(current))}</small></h1></div>`
    : head('맵', ['#feed', '추천'], { side: sideLink('#feed', '목록으로 보기', 'list') });

function draw(app, entering = false) {
  app.innerHTML = `<div class="map-page">${mapHead()}<div class="map-stage${entering ? ' enter' : ''}">
      ${current ? regionHtml(current) : hubHtml()}${playerHtml()}</div>${current ? toolsHtml() : ''}
    <p class="muted map-help">${
      current
        ? '가까이 있을수록 나와 잘 맞아요. 사람을 누르면 프로필을 보고 바로 관심을 보낼 수 있어요. 관심은 상대에게 알리지 않아요.'
        : '좋아하는 데이트가 여러 개인 사람은 여러 곳에서 만날 수 있어요.'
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
  app.querySelectorAll('[data-region]').forEach(b => {
    b.onclick = () => go(REGIONS[Number(b.dataset.region)]);
  });
  const hub = app.querySelector('#toHub');
  if (hub) hub.onclick = () => go(null);
  const next = app.querySelector('#nextPeople');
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
    const [first, love, profile, photos] = await Promise.all([
      api.get('/recommendations'),
      api.get('/assessments/love-language/me').catch(() => []),
      api.get('/me/profile').catch(() => null),
      api.get('/me/photos').catch(() => []),
    ]);
    let feed = first;
    people = [...feed.items];
    for (let i = 1; i < MAX_PAGES && feed.next_cursor; i++) {
      feed = await api.get(`/recommendations?cursor=${encodeURIComponent(feed.next_cursor)}`);
      people.push(...feed.items);
    }
    const mine = photos.find(p => p.is_primary) ?? photos[0];
    me = { face: mine?.thumb_url || mine?.url || art(love.find(r => r.perspective === 'RECEIVE')?.character), styles: profile?.date_styles ?? [] };
  } catch (e) {
    app.innerHTML = failed(e);
    return;
  }
  if (!people.length) {
    app.innerHTML = `${head('맵', ['#feed', '추천'])}${empty('아직 지도가 비어 있어요', '추천이 생기면 여기에 사람들이 나타나요.', ['추천 목록으로', '#feed'])}`;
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
