// 광장과 연애테스트 6종(lovetest/)을 잇는 곳. 문항과 그림이 커서 목록을 보거나 테스트를 열 때 따로 받는다.
import { esc, failed, loading } from './ui.js';

const GROUPS = [
  ['가볍게 테스트', '한 문항씩 톡톡, 2~3분이면 끝나요'],
  ['이야기 속으로', '내가 고른 대로 다음 장면과 결말이 달라져요'],
];
const SHAPES = 3; // 묶음마다 카드 세 장. 받는 동안에도 같은 자리를 차지해 아래 목록이 밀리지 않는다

let loaded;
/** 받다가 끊기면 다음에 다시 받는다. */
const load = () => (loaded ??= import('./lovetest/index.js').catch(error => {
  loaded = undefined;
  throw error;
}));

export const lovetestShelf = () => `<div class="lt-shelf" aria-busy="true">${GROUPS.map(([name, about], i) =>
  `<section aria-labelledby="ltGroup${i}"><h3 id="ltGroup${i}">${name}<small>${about}</small></h3>
    <div class="lt-cards">${'<span class="lt-card lt-blank" aria-hidden="true"></span>'.repeat(SHAPES)}</div></section>`).join('')}</div>`;

const card = (t, { state, label }) => `<a class="lt-card" href="#lovetest/${t.id}" data-state="${state}">
    <span class="lt-cover"><img src="${esc(t.cover.still)}" alt="" width="800" height="450"><em>${esc(t.length)}</em></span>
    <span class="lt-about"><strong>${esc(t.title)}</strong><span>${esc(t.lead)}</span><small>${esc(label)}</small></span></a>`;

let listAt = 'home'; // 테스트를 연 목록. '목록으로'를 누르면 여기로 돌아간다
/** 목록 자리에 카드 여섯 장을 채운다. */
export async function fillShelf(app, from) {
  const shelf = app.querySelector('.lt-shelf');
  let tests;
  try {
    tests = await load();
  } catch {
    // 이 묶음만 못 받은 것이라 광장의 다른 내용은 그대로 둔다
    shelf.removeAttribute('aria-busy');
    shelf.innerHTML = '<div class="box"><p>연애테스트를 불러오지 못했어요.</p><button type="button">다시 불러오기</button></div>';
    shelf.querySelector('button').onclick = () => {
      shelf.outerHTML = lovetestShelf();
      fillShelf(app, from);
    };
    return;
  }
  if (!shelf.isConnected) return; // 그사이 다른 메뉴로 옮겼다
  shelf.removeAttribute('aria-busy');
  shelf.querySelectorAll('.lt-cards').forEach((box, i) => {
    box.innerHTML = tests.LOVETESTS.filter(t => t.group === GROUPS[i][0]).map(t => card(t, tests.lovetestProgress(t.id))).join('');
  });
  shelf.onclick = () => {
    listAt = from;
  };
  // 마우스를 올리거나 키보드로 고른 카드의 그림만 움직인다
  const still = matchMedia('(prefers-reduced-motion: reduce)');
  tests.LOVETESTS.forEach(t => {
    const link = shelf.querySelector(`[href="#lovetest/${t.id}"]`);
    const image = link.querySelector('img');
    const play = on => () => {
      if (!still.matches) image.src = on ? t.cover.src : t.cover.still;
    };
    link.onmouseenter = link.onfocus = play(true);
    link.onmouseleave = link.onblur = play(false);
  });
}

export async function lovetestPage(app, id) {
  app.innerHTML = loading('이야기를 펼치는 중이에요');
  let tests;
  try {
    tests = await load();
  } catch (error) {
    app.innerHTML = failed(error);
    return;
  }
  if (!app.isConnected) return;
  const onExit = () => {
    location.hash = listAt;
  };
  if (!tests.openLovetest(app, id, { onExit })) location.replace('#home'); // 없는 테스트 주소
}
