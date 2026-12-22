// 연애테스트 6종. 바깥에서는 LOVETESTS(카드 자료), lovetestProgress(진행 상태), openLovetest(화면 열기)만 쓴다.
// 자료는 data/, 분기와 판정은 logic.js, 결과 글은 results.js, 테스트마다 다른 화면은 shows/. 연결 방법은 README.md 에 있다.
import { openClassic } from './classic.js';
import { createGame } from './game.js';
import { problems, restore, total } from './logic.js';
import { SHOWS } from './shows/index.js';
import { read } from './store.js';
import { WORKS } from './works.js';

export { LOVETESTS } from './works.js';

/** 카드에 붙일 진행 상태. { state: 'new' | 'doing' | 'done', label } */
export function lovetestProgress(id) {
  const work = WORKS[id];
  const { picks, step, done } = restore(work, read(id));
  if (done) return { state: 'done', label: '결과 다시 보기' };
  if (!picks.length) return { state: 'new', label: '아직 안 해 봤어요' };
  return { state: 'doing', label: `${step + 1} / ${total(work)} 이어서 하기` };
}

/** root 안에 테스트를 연다. onExit 는 목록으로 돌아갈 때 부른다. 없는 id 면 false. */
export function openLovetest(root, id, { onExit }) {
  const work = Object.hasOwn(WORKS, id) ? WORKS[id] : null;
  if (!work) return false;
  if (SHOWS[id]) SHOWS[id](createGame(root, work, { onExit }));
  else openClassic(root, work, { onExit });
  return true;
}

/** 자료 점검. 견본 화면과 테스트에서 쓴다. */
export const lovetestProblems = () => Object.fromEntries(Object.values(WORKS).map(w => [w.id, problems(w)]));
