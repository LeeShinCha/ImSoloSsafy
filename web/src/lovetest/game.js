// 채점·분기·저장·이어 하기를 맡고, 보이는 것은 모두 shows/<id>/index.js 의 show(game) 에 맡긴다.
//
//   export default function show(game) {
//     if (game.done) result(); else cover();   // 한 번만 불린다. 이후 화면 전환은 show 가 스스로 한다
//   }
//
// 읽기   game.id  game.work  game.count  game.step(0부터)  game.picks  game.done  game.begun  game.view('W'|'M')  game.name  game.me  game.partner
// 장면   game.scene(i = step) → { id, where, season, channel, area, art, ask, lines: [{ side, name, text }], options: [{ id, axis, label, reaction }], picked }
//          side: 'story' 지문 · 'me' 나 · 'you' 상대 · 'other' 그 밖의 인물.  picked: 이미 고른 선택지(없으면 null)
// 진행   game.pick(optionId) → 고른 선택지. 답이 바뀌면 그 뒤 기록은 지워진다. 자리(step)는 그대로다
//        game.next() → 'scene' | 'result'        다음 장면으로. 마지막이면 done 이 된다
//        game.back() → boolean                    앞 장면으로. 첫 장면이면 false
//        game.goto(i)                             이미 답한 장면(또는 바로 다음)으로
//        game.setView('M')  game.setName('…')  game.restart()  game.retry()(갈림길부터 다시, 이야기 3종)  game.exit()(목록으로)
// 결과   game.result() → { title, copy, epilogue[], notes[2], word, art, back?, areas?, tries?, found, retryFrom }
//        await game.share() → { how: 'shared' | 'copied' | 'cancelled' | 'manual', text }    manual 이면 text 를 화면에 보여 준다
//        await game.saveCard(canvas?)             결과 그림 저장. canvas 를 주면 그 그림을, 안 주면 기본 카드를 저장한다
// 화면   game.mount(html, focusSelector?) → section  화면을 통째로 바꾼다. 타이머를 지우고 아래 early() 를 새로 센다
//          section 에는 class="lt-show" data-show="<id>" 가 붙고, --room 에 (머리글과 아래 메뉴를 뺀) 보이는 높이가 px 로 들어간다
//          CSS 는 모두 [data-show=<id>] 안에서만 쓰고, @keyframes 이름은 테스트별 앞머리를 붙인다
//        game.fresh()  game.early() → boolean     화면이나 선택지가 막 나타난 350ms 동안 true. 두 번 탭이 새 단추를 누르지 않게 막는다
//        game.later(fn, ms) → cancel()            기다리기. 화면을 떠나면 사라지고, 다른 탭에 가려진 동안에는 부르지 않는다
//        game.still()  game.setStill(bool)        움직임을 멈출지. true 면 움직임·타이핑·기다림 없이 바로 보여 준다
//        game.remaining() → '3장면 남았어요'      game.esc(text)
import { esc } from '../ui.js';
import { backdropUrl } from './backdrop.js';
import { download, resultCard } from './card.js';
import { choose, remainingText, restore, sceneAt, total, turningPoint } from './logic.js';
import { resultText, shareText } from './results.js';
import { isStill, setStill } from './still.js';
import { read, write } from './store.js';

const GUARD = 350;

/** 머리글과 아래에 붙은 메뉴를 뺀 높이 */
function fit(section) {
  const nav = document.querySelector('#siteNav')?.getBoundingClientRect();
  const below = nav && nav.top > innerHeight / 2 ? innerHeight - nav.top : 0;
  const above = section.getBoundingClientRect().top + scrollY;
  section.style.setProperty('--room', `${Math.max(420, Math.round(innerHeight - above - below))}px`);
}
addEventListener('resize', () => document.querySelectorAll('.lt-show').forEach(fit));

export function createGame(root, work, { onExit }) {
  let state = restore(work, read(work.id));
  let shownAt = 0;
  let section = null;
  const waits = new Set();
  const save = () => write(work.id, state);
  const partner = () => (work.views ? work.views[state.view].partner : work.partner);
  const me = () => state.name.trim() || '나';

  const line = ([who, text]) => {
    if (!who) return { side: 'story', name: '', text };
    if (who === 'me') return { side: 'me', name: me(), text };
    return who === 'you' ? { side: 'you', name: partner(), text } : { side: 'other', name: who, text };
  };

  const game = {
    id: work.id,
    work,
    count: total(work),
    esc,
    get step() { return state.step; },
    get picks() { return state.picks; },
    get done() { return state.done; },
    get begun() { return state.picks.length > 0; },
    get view() { return state.view; },
    get name() { return state.name; },
    get me() { return me(); },
    get partner() { return partner(); },

    scene(i = state.step) {
      const scene = sceneAt(work, i, state.picks, state.view);
      return { ...scene, lines: scene.lines.map(line), picked: scene.options.find(o => o.id === state.picks[i]) ?? null };
    },
    pick(id) {
      const option = game.scene().options.find(o => o.id === id);
      state.picks = choose(state.picks, state.step, id);
      save();
      return option;
    },
    next() {
      if (!state.picks[state.step]) return 'scene';
      if (state.step === game.count - 1) state.done = true;
      else state.step += 1;
      save();
      return state.done ? 'result' : 'scene';
    },
    back() {
      if (state.step === 0) return false;
      state.step -= 1;
      save();
      return true;
    },
    goto(i) {
      state.step = Math.min(Math.max(i, 0), state.picks.length, game.count - 1);
      save();
    },
    setView(view) {
      if (view === state.view || !work.views?.[view]) return;
      state = { ...state, view, picks: [], step: 0, done: false }; // 시점이 바뀌면 다른 이야기다
      save();
    },
    setName(name) {
      state.name = name.slice(0, 10);
      save();
    },
    restart() {
      state = { ...state, picks: [], step: 0, done: false };
      write(work.id, null);
    },
    retry() {
      const from = turningPoint(resultText(work, state.picks, state.view).found);
      state = { ...state, picks: state.picks.slice(0, from), step: from, done: false };
      save();
    },
    exit: () => onExit(),

    result() {
      const result = resultText(work, state.picks, state.view);
      return { ...result, retryFrom: turningPoint(result.found) };
    },
    remaining: () => remainingText(work, state.step),
    async share() {
      const text = shareText(work, game.result());
      if (navigator.share) {
        try {
          await navigator.share({ text });
          return { how: 'shared', text };
        } catch (e) {
          if (e.name === 'AbortError') return { how: 'cancelled', text }; // 사용자가 공유 창을 닫았다
        }
      }
      try {
        await navigator.clipboard.writeText(text);
        return { how: 'copied', text };
      } catch {
        return { how: 'manual', text };
      }
    },
    async saveCard(canvas) {
      const r = game.result();
      const blob = canvas
        ? await new Promise((done, fail) => canvas.toBlob(b => (b ? done(b) : fail(new Error('card'))), 'image/png'))
        : await resultCard({ test: work.title, title: r.title, summary: r.copy, image: r.art.moving ? r.art.still : r.art.src, spare: backdropUrl(r.art.stage) });
      download(blob, `${work.title}.png`);
    },

    mount(html, focus) {
      waits.forEach(clearTimeout);
      waits.clear();
      root.innerHTML = `<section class="lt-show" data-show="${work.id}">${html}</section>`;
      section = root.firstElementChild;
      fit(section);
      game.fresh();
      if (focus) section.querySelector(focus)?.focus({ preventScroll: true });
      if (root.getBoundingClientRect().top < 0) root.scrollIntoView({ block: 'start' });
      return section;
    },
    fresh() {
      shownAt = performance.now();
    },
    early: () => performance.now() - shownAt < GUARD,
    later(fn, ms) {
      const home = section;
      let timer;
      const set = wait => {
        timer = setTimeout(() => {
          waits.delete(timer);
          if (!home?.isConnected) return;
          if (document.hidden) set(300);
          else fn();
        }, wait);
        waits.add(timer);
      };
      set(ms);
      return () => {
        clearTimeout(timer);
        waits.delete(timer);
      };
    },
    still: isStill,
    setStill,
  };
  return game;
}
