// 사이트 전체 움직임. 화면을 옮길 때는 짧고 조용하게 하고, 큰 움직임은 관심을 보낼 때와 매칭된 순간에만 쓴다.
// - startMotion(sectionOf): 한 번만 부른다. sectionOf(page)는 주소의 화면 이름(home, test …)이 속한 메뉴를 돌려준다.
//   메뉴가 바뀌면 내용이 바로 나타나고, 같은 메뉴 안에서는 옆으로 살짝 밀려 들어온다.
// - playScene(): 주소가 그대로인데 장면이 바뀔 때(로그인 직후 등) 직접 부른다.
// - questionMotion(root, step): 테스트에서 문항을 다시 그릴 때 붙일 class 이름. 문항 번호가 바뀐 때만 움직인다.
// 움직임을 줄인 설정(prefers-reduced-motion)에서는 아무것도 하지 않는다.

const reduced = () => matchMedia('(prefers-reduced-motion: reduce)').matches;
const EASE = 'cubic-bezier(.2, .75, .25, 1)';
const ENTER = {
  section: { frames: [{ opacity: 0 }, { opacity: 1 }], duration: 180, gap: 0 },
  next: { frames: [{ opacity: 0, translate: '18px 0' }, { opacity: 1, translate: '0 0' }], duration: 220, gap: 0 },
  back: { frames: [{ opacity: 0, translate: '-18px 0' }, { opacity: 1, translate: '0 0' }], duration: 220, gap: 0 },
};

let waiting; // 새 화면의 내용이 들어오기를 기다리는 관찰자
function enterWith(kind) {
  waiting?.disconnect();
  const { frames, duration, gap } = ENTER[kind];
  const enter = () => {
    const items = [...(document.querySelector('#app')?.children ?? [])];
    // 로딩 화면과 처음 안내는 자기 움직임이 따로 있다
    if (!items.length || items.some(el => el.matches('.loading, .gate-stage'))) return;
    waiting?.disconnect();
    waiting = undefined;
    items.slice(0, 6).forEach((el, i) => el.animate?.(frames, { duration, delay: i * gap, easing: EASE, fill: 'backwards' }));
  };
  waiting = new MutationObserver(enter);
  waiting.observe(document.body, { childList: true, subtree: true });
}

export function playScene(kind = 'section') {
  if (reduced()) return;
  enterWith(kind);
}

const pageOf = url => (new URL(url, location.href).hash.slice(1) || 'home').split('/')[0];

let started = false;
export function startMotion(sectionOf = page => page) {
  if (started) return;
  started = true;
  const trail = [location.href]; // 지나온 주소. 바로 앞 주소로 가면 뒤로 가기로 본다
  addEventListener('hashchange', event => {
    const back = trail.length > 1 && trail[trail.length - 2] === event.newURL;
    if (back) trail.pop();
    else trail.push(event.newURL);
    const moved = sectionOf(pageOf(event.oldURL)) !== sectionOf(pageOf(event.newURL));
    playScene(moved ? 'section' : back ? 'back' : 'next');
  });
  document.addEventListener('click', event => {
    if (reduced()) return;
    const button = event.target.closest?.('button, .btn');
    if (!button || button.closest('.community-panel')) return; // 구현점 2·3·4 화면은 건드리지 않는다
    if (button.matches('.primary') || button.closest('.chips, .levels, .tabs')) {
      if (button.closest('.paper-list')) return; // 폭을 다 쓰는 줄은 커지면 목록 밖으로 잘린다
      button.animate?.([{ scale: .94 }, { scale: 1.05 }, { scale: 1 }], { duration: 190, easing: 'ease-out' });
    }
  });
}

export function questionMotion(root, step) {
  const before = root.dataset.shownStep;
  root.dataset.shownStep = step;
  if (before === undefined) return 'enter-first';
  if (Number(before) === step) return '';
  return Number(before) < step ? 'enter-next' : 'enter-back';
}
