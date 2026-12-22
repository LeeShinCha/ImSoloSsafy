// 사이트 전체 움직임. 장면이 바뀔 때는 크게, 단추는 짧게.
// - startMotion(sectionOf): 한 번만 부른다. sectionOf(page)는 주소의 화면 이름(home, test …)이 속한 메뉴를 돌려준다.
//   메뉴가 바뀌면 꽃바람이 지나가며 내용이 떠오르고, 같은 메뉴 안에서는 옆으로 살짝 밀려 들어온다.
// - playScene(): 주소가 그대로인데 장면이 바뀔 때(로그인 직후 등) 직접 부른다.
// - questionMotion(root, step): 테스트에서 문항을 다시 그릴 때 붙일 class 이름. 문항 번호가 바뀐 때만 움직인다.
// 움직임을 줄인 설정(prefers-reduced-motion)에서는 아무것도 하지 않는다.

const reduced = () => matchMedia('(prefers-reduced-motion: reduce)').matches;
const EASE = 'cubic-bezier(.2, .75, .25, 1)';
const ENTER = {
  section: { frames: [{ opacity: 0, translate: '0 34px' }, { opacity: 1, translate: '0 0' }], duration: 620, gap: 85 },
  next: { frames: [{ opacity: 0, translate: '22px 0' }, { opacity: 1, translate: '0 0' }], duration: 300, gap: 0 },
  back: { frames: [{ opacity: 0, translate: '-22px 0' }, { opacity: 1, translate: '0 0' }], duration: 300, gap: 0 },
};

let waiting; // 새 화면의 내용이 들어오기를 기다리는 관찰자
function enterWith(kind) {
  waiting?.disconnect();
  const { frames, duration, gap } = ENTER[kind];
  const enter = () => {
    const items = [...(document.querySelector('#app')?.children ?? [])];
    // 로딩 화면과 문지기 안내는 자기 움직임이 따로 있다
    if (!items.length || items.some(el => el.matches('.palace-loading, .gate-stage'))) return;
    waiting?.disconnect();
    waiting = undefined;
    items.slice(0, 6).forEach((el, i) => el.animate?.(frames, { duration, delay: i * gap, easing: EASE, fill: 'backwards' }));
  };
  waiting = new MutationObserver(enter);
  waiting.observe(document.body, { childList: true, subtree: true });
}

/** 꽃바람: 화면을 가로질러 한 번 지나간다. 누르는 것을 막지 않는다. */
function blow() {
  document.querySelector('.scene-wind')?.remove();
  const wind = document.createElement('div');
  wind.className = 'scene-wind';
  wind.setAttribute('aria-hidden', 'true');
  wind.innerHTML = Array.from({ length: 22 }, (_, i) =>
    `<i style="--y:${(i * 37 + 9) % 100}%;--late:${(i * 53) % 260}ms;--time:${620 + (i * 91) % 300}ms;--size:${10 + (i * 7) % 17}px;--rise:${-8 - (i * 11) % 26}vh"></i>`,
  ).join('');
  document.body.append(wind);
  setTimeout(() => wind.remove(), 1250);
}

export function playScene(kind = 'section') {
  if (reduced()) return;
  if (kind === 'section') blow();
  enterWith(kind);
}

const pageOf = url => (new URL(url, location.href).hash.slice(1) || 'home').split('/')[0];

/** 단추를 누른 자리에서 꽃잎 몇 장이 튄다. 중요한 단추(.primary)에만 쓴다. */
function burst(x, y) {
  const spot = document.createElement('div');
  spot.className = 'press-petals';
  spot.setAttribute('aria-hidden', 'true');
  spot.style.cssText = `left:${x}px;top:${y}px`;
  spot.innerHTML = Array.from({ length: 6 }, (_, i) => `<i style="--angle:${i * 60 - 80}deg"></i>`).join('');
  document.body.append(spot);
  setTimeout(() => spot.remove(), 460);
}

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
    if (button.matches('.primary')) {
      const box = button.getBoundingClientRect();
      // 키보드로 누르면 좌표가 0이라 단추 가운데를 쓴다
      burst(event.clientX || box.left + box.width / 2, event.clientY || box.top + box.height / 2);
    } else if (button.closest('.chips, .levels, .tabs')) {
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
