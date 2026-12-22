// 고른 답으로 결과 화면에 쓸 글을 만든다. 화면은 여기서 받은 글을 esc() 해서 그리기만 한다.
import { axisOf, latest, optionAt, outcome, say } from './logic.js';

const quote = text => `‘${text.replace(/[‘’“”]/g, '').replace(/\.$/, '')}’`;

function vote(work, picks, view, found) {
  const result = work.results[found.key];
  const label = axis => optionAt(work, latest(picks, axis), picks, view).label;
  const other = found.second ? work.results[found.second] : null;
  return {
    notes: [
      `${quote(label(found.key))} — ${result.because}`,
      other ? `${quote(label(found.second))} — ${other.also}` : work.onlyOne,
    ],
    back: work.back && {
      title: '두 번째로 보이는 매력',
      text: other ? result.back[found.second] : work.back,
      quote: other ? `내가 고른 답: ${quote(label(found.second))}` : '',
    },
  };
}

function scale(work, picks, view, found) {
  const { points, tops, areas } = found;
  const answer = i => `${quote(work.scenes[i].ask)}에는 ${quote(optionAt(work, i, picks, view).label)}`;
  const inTop = points.map((p, i) => (tops.includes(work.scenes[i].area) ? p : -1));
  const high = inTop.indexOf(Math.max(...inTop));
  const low = points.lastIndexOf(Math.min(...points));
  return {
    notes: found.sum === 0
      ? ['열두 문항 모두에서 내 할 일과 약속을 그대로 이어 갔어요.', '연애가 시작돼도 내 달력의 모양이 잘 바뀌지 않는 편이에요.']
      : [`${answer(high)} — 요즘 마음이 가장 자주 머문 자리예요.`, `${answer(low)} — 내 리듬이 비교적 편안했던 자리예요.`],
    areas: Object.entries(areas).map(([key, point]) => ({ key, label: work.areas[key].label, point, top: tops.includes(key) })),
    tries: tops.map(key => ({ key, label: work.areas[key].label, text: work.areas[key].try })),
    word: tops.length ? '' : work.calm,
  };
}

function story(work, picks, view, found) {
  const result = work.results[found.key];
  const t = text => say(text, view);
  const label = i => quote(optionAt(work, i, picks, view).label);
  const mine = { 1: 'A', 2: 'B', 3: 'C' }[found.key];
  const first = mine
    ? `${latest(picks, mine, 9) + 1}장 ${label(latest(picks, mine, 9))} — ${t(work.because[mine])}`
    : `10장 ${label(9)} — ${t(result.because)}`;
  return {
    epilogue: found.key === '5'
      ? [t(result.epilogue), t(result.recall[axisOf(picks[2])])]
      : [t(result.epilogue), t(result.after[found.last])],
    notes: [first, `6장 ${label(5)} — ${t(work.turn[axisOf(picks[5])])}`],
  };
}

export function resultText(work, picks, view) {
  const found = outcome(work, picks);
  const result = work.results[found.key];
  const made = { vote, scale, story }[work.kind](work, picks, view, found);
  return {
    found,
    title: say(result.title, view),
    copy: say(result.copy, view),
    art: result.art,
    epilogue: (result.epilogue ? [say(result.epilogue, view)] : []),
    word: say(result.word, view),
    ...made,
    ...(made.word ? { word: made.word } : {}),
  };
}

/** 공유 문구: 테스트명, 결과 제목, 한 줄 카피만. 점수·응답·이름은 넣지 않는다. */
export const shareText = (work, result) => `[나는 쏠로싸피] ${work.title}\n${result.title}\n${result.copy}`;
