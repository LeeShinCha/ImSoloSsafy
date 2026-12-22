// 화면을 받아 오는 동안 보여 주는 궁궐 문.
// - loading()은 글자(HTML)만 돌려준다. 예전 loading()을 쓰던 곳을 그대로 두고 바꿔 끼울 수 있다.
// - #app 바로 아래에 넣으면 문이 있는 큰 화면, 상자나 틀 안에 넣으면 초롱 하나짜리 작은 표시가 된다 (palace-loading.css).
// - watchLoading()을 한 번 부르면, 오래 걸린 화면이 준비됐을 때 문이 열리면서 내용이 나타난다. 부르지 않아도 로딩 표시는 나온다.
import { lantern } from './lantern.js';
import { themeImage } from './theme.js';

const petals = (count, style) =>
  Array.from({ length: count }, (_, i) => `<i style="${style(i)}"></i>`).join('');

// 문틈으로 들어와 계속 날리는 꽃잎
const falling = petals(9, i =>
  `--x:${(i * 37 + 12) % 100}%;--late:${(i * 11) % 40 / 10}s;--time:${4.2 + (i % 4) * .7}s;--size:${9 + (i * 5) % 7}px`);

// 문 앞에 하나씩 내려앉아 쌓이는 꽃잎. 가운데가 높고 양옆이 낮다.
const PILE = 38;
const piled = petals(PILE, i => {
  const far = ((i * .618) % 1) ** 1.35; // 0이면 가운데, 1이면 끝
  const x = 50 + (i % 2 ? 1 : -1) * far * 49;
  const y = (1 - far) ** 1.6 * 24 * ((i * .37) % 1) - 1;
  return `--x:${x.toFixed(1)}%;--y:${y.toFixed(1)}px;--turn:${(i * 47) % 160 - 80}deg;--late:${(.25 + i * .16).toFixed(2)}s;--size:${11 + (i * 3) % 7}px`;
});

export const loading = (message = '궁궐 문을 여는 중이에요') => `<div class="palace-loading" role="status">
  <div class="palace-scene" aria-hidden="true">
    ${themeImage('interior', 'class="palace-hall" loading="lazy"')}
    <div class="palace-doors">
      <div class="palace-leaf palace-left">${themeImage('gate', 'loading="lazy" draggable="false"')}</div>
      <div class="palace-leaf palace-right">${themeImage('gate', 'loading="lazy" draggable="false"')}</div>
    </div>
    <div class="palace-light"></div>
    <div class="palace-petals">${falling}</div>
    <div class="palace-pile">${piled}</div>
  </div>
  <span class="palace-lantern" aria-hidden="true">${lantern}</span>
  <p class="palace-text"><strong>${message}</strong><span>불러오는 중이에요…</span></p>
  <p class="palace-slow">조금 오래 걸리고 있어요. 잠시만 더 기다려 주세요.</p>
</div>`;

const HOLD = 180; // 이보다 빨리 끝나면 로딩 화면이 아예 보이지 않는다 (CSS의 --hold와 같은 값)
const WORTH = 420; // 이만큼 보인 뒤에만 문을 연다. 잠깐 스친 화면에서는 바로 내용을 보여 준다
const OPENING = 820;

const reduced = () => matchMedia('(prefers-reduced-motion: reduce)').matches;
const pageLoading = parent => parent?.id === 'app' && parent.querySelector(':scope > .palace-loading');

let watching = false;
export function watchLoading() {
  if (watching) return;
  watching = true;
  let startedAt = 0;
  let endedAt = -1e9;
  let node = null;
  let place = null;

  const measure = () => {
    const scene = node?.isConnected && node.querySelector('.palace-scene');
    if (!scene) return;
    const { left, top, width, height } = scene.getBoundingClientRect();
    place = { left, top: top + scrollY, width, height };
  };

  const begin = next => {
    const now = performance.now();
    // 화면 전체 로딩 → 그 화면의 로딩처럼 바로 이어지면 처음부터 다시 시작하지 않고 이어서 움직인다
    if (now - endedAt > 120) startedAt = now;
    node = next;
    place = null;
    node.style.setProperty('--shown', `${Math.round(now - startedAt)}ms`);
    requestAnimationFrame(measure);
  };

  const openDoors = old => {
    if (!place || reduced() || performance.now() - startedAt < HOLD + WORTH) return;
    const scene = old.querySelector('.palace-scene');
    scene.classList.add('is-opening');
    Object.assign(scene.style, {
      left: `${place.left}px`,
      top: `${place.top - scrollY}px`,
      width: `${place.width}px`,
      height: `${place.height}px`,
    });
    document.body.append(scene);
    setTimeout(() => scene.remove(), OPENING);
  };

  new MutationObserver(records => {
    const current = pageLoading(document.querySelector('#app'));
    if (current === node) return;
    if (node) {
      const old = node;
      const parent = records.find(r => [...r.removedNodes].includes(old))?.target;
      node = null;
      endedAt = performance.now();
      // 같은 화면에 진짜 내용이 들어왔을 때만 연다. 다른 메뉴로 갔거나, 실패했거나, 문지기 안내가 뜨면 그냥 사라진다.
      const ready = !current && parent?.isConnected && parent.childElementCount > 0;
      if (ready && !parent.querySelector('[data-reload], .gate-stage')) openDoors(old);
    }
    if (current) begin(current);
  }).observe(document.body, { childList: true, subtree: true });
  addEventListener('resize', measure);

  const already = pageLoading(document.querySelector('#app'));
  if (already) begin(already);
}
