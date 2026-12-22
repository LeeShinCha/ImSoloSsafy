// 연애테스트의 분기와 판정만 모은 곳. 화면과 저장소를 쓰지 않아 node --test 로 바로 확인한다.
//   vote  최다 득표 (첫인상·집사)      scale 0~3점 합계 (연애 의존도)      story 10장면 이야기 (결혼·황후·사내연애)
// picks 는 앞에서부터 고른 선택 ID 목록이다. 점수와 변형은 저장하지 않고 늘 picks 에서 다시 계산한다.
export const VIEWS = ['W', 'M'];

/** 문구는 글자 하나이거나 시점별 { W, M } 이다. */
export const say = (text, view) => (text && typeof text === 'object' && !Array.isArray(text) && 'W' in text ? text[view] : text) ?? '';

export const total = work => work.scenes.length;

export const remainingText = (work, step) => {
  const left = total(work) - step;
  const unit = work.kind === 'story' ? '장면' : '개';
  if (left === 1) return work.kind === 'story' ? '마지막 장면이에요' : '마지막 질문이에요';
  return `${left}${unit} 남았어요`;
};

const ORDERS = [[0, 1, 2], [2, 0, 1], [1, 2, 0], [0, 2, 1], [2, 1, 0], [1, 0, 2]];
/** 버튼 순서를 장면마다 바꾼다. 채점은 순서가 아니라 ID로 한다. */
function arrange(kind, options, index) {
  if (kind === 'story') return ORDERS[index % ORDERS.length].map(i => options[i]);
  if (kind === 'vote') return options.map((_, i) => options[(i + index) % options.length]);
  return options; // 0~3점 응답은 순서를 바꾸면 읽기 어렵다
}

const sceneId = (work, index) => `${work.id}-${String(index + 1).padStart(2, '0')}`;

/** 앞선 선택을 반영한 장면. 변형이 있으면 대사를 더하고 같은 성향의 선택지 하나를 바꾼다. */
export function sceneAt(work, index, picks, view = 'W') {
  const scene = work.scenes[index];
  const id = sceneId(work, index);
  const from = scene.after === undefined ? null : axisOf(picks[scene.after - 1]);
  const variant = from ? scene.variants[from] : null;
  const options = Object.entries(scene.options).map(([axis, [label, reaction]]) => {
    const swap = variant && axis === from;
    const [l, r] = swap ? variant.option : [label, reaction];
    return { id: `${id}-${axis}${swap ? '-later' : ''}`, axis, label: say(l, view), reaction: say(r, view) };
  });
  return {
    ...scene,
    id,
    where: say(scene.where, view),
    ask: say(scene.ask, view),
    lines: [...say(scene.lines, view), ...(variant ? say(variant.lines, view) : [])],
    options: arrange(work.kind, options, index),
  };
}

/** 선택 ID 에서 성향을 읽는다: marriage-05-A-later → A */
export const axisOf = pick => (pick ? pick.replace(/-later$/, '').split('-').pop() : null);

export const optionAt = (work, index, picks, view) => sceneAt(work, index, picks, view).options.find(o => o.id === picks[index]);

/** index 장면에서 id 를 고른다. 답이 바뀌면 그 뒤 기록을 버리고, 같은 답이면 그대로 둔다. */
export const choose = (picks, index, id) => (picks[index] === id ? picks : [...picks.slice(0, index), id]);

/** 저장된 기록에서 지금도 있는 선택만 앞에서부터 이어 살린다. */
export function restore(work, saved) {
  const view = work.views && VIEWS.includes(saved?.view) ? saved.view : 'W';
  const name = typeof saved?.name === 'string' ? saved.name.slice(0, 10) : '';
  const picks = [];
  if (Array.isArray(saved?.picks)) {
    for (let i = 0; i < total(work) && i < saved.picks.length; i += 1) {
      if (!sceneAt(work, i, picks, view).options.some(o => o.id === saved.picks[i])) break;
      picks.push(saved.picks[i]);
    }
  }
  const limit = Math.min(picks.length, total(work) - 1);
  const step = Number.isInteger(saved?.step) ? Math.min(Math.max(saved.step, 0), limit) : 0;
  return { view, name, picks, step, done: saved?.done === true && picks.length === total(work) };
}

/** 최다 득표. 동점이면 first 를 먼저 보고, 아니면 뒤에서부터 가장 최근에 고른 쪽. 아무도 고르지 않았으면 null. */
export function leader(axes, votes, first) {
  const count = axis => votes.filter(v => v === axis).length;
  const most = Math.max(...axes.map(count));
  if (most === 0) return null;
  const tied = axes.filter(axis => count(axis) === most);
  if (tied.includes(first)) return first;
  return [...votes].reverse().find(v => tied.includes(v));
}

function voteOutcome(work, votes) {
  const axes = Object.keys(work.results);
  const key = leader(axes, votes);
  return { key, second: leader(axes.filter(a => a !== key), votes) };
}

function scaleOutcome(work, votes) {
  const points = votes.map((v, i) => (work.scenes[i].reverse ? 3 - Number(v) : Number(v)));
  const areas = Object.fromEntries(Object.keys(work.areas).map(area => [area, 0]));
  points.forEach((p, i) => {
    areas[work.scenes[i].area] += p;
  });
  const sum = points.reduce((a, b) => a + b, 0);
  const key = Object.keys(work.results).find(k => sum <= work.results[k].max);
  const most = Math.max(...Object.values(areas));
  return { key, sum, points, areas, tops: sum === 0 ? [] : Object.keys(areas).filter(a => areas[a] === most) };
}

function storyOutcome(votes) {
  const last = votes[9];
  const before = votes.slice(0, 9);
  if (last === 'C') return { key: '5', last };
  const counts = ['A', 'B', 'C'].map(a => before.filter(v => v === a).length);
  if (counts.every(n => n === 3)) return { key: '4', last };
  return { key: { A: '1', B: '2', C: '3' }[leader(['A', 'B', 'C'], before, last)], last };
}

/** 다 고르지 않았으면 null. */
export function outcome(work, picks) {
  if (picks.length !== total(work)) return null;
  const votes = picks.map(axisOf);
  if (work.kind === 'vote') return voteOutcome(work, votes);
  if (work.kind === 'scale') return scaleOutcome(work, votes);
  return storyOutcome(votes);
}

/** 그 성향으로 가장 최근에 고른 장면 번호(0부터). 없으면 -1 */
export const latest = (picks, axis, until = picks.length) => picks.slice(0, until).map(axisOf).lastIndexOf(axis);

/** ‘다른 선택 해보기’가 돌아갈 장면(0부터): 마지막 의사로 끝났으면 10장, 아니면 6장. */
export const turningPoint = found => (found.key === '5' ? 9 : 5);

/** 자료의 빠진 곳을 찾는다. 빈 배열이면 화면에 올려도 된다. */
export function problems(work) {
  const found = [];
  const views = work.views ? VIEWS : ['W'];
  const words = (text, where) => {
    for (const view of views) {
      const value = say(text, view);
      if (typeof value !== 'string' || !value.trim()) found.push(`${where}: 문구가 없음 (${view})`);
    }
  };
  const art = (scene, where) => {
    if (!scene?.src || !scene.alt) found.push(`${where}: 그림 이름이나 설명이 없음`);
    if (scene?.moving && !scene.still) found.push(`${where}: 멈춘 그림이 없음`);
  };
  if (work.count !== total(work)) found.push(`장면이 ${total(work)}개 (${work.count}개여야 함)`);
  for (const key of ['title', 'lead', 'length', 'teaser']) words(work[key], key);
  art(work.cover, '표지');
  work.scenes.forEach((scene, i) => {
    const at = `${i + 1}번`;
    art(scene.art, at);
    // 변형이 있는 장면은 앞선 선택 세 가지를 모두 펼쳐 본다
    const routes = scene.after === undefined ? [[]] : ['A', 'B', 'C'].map(a => Object.assign([], { [scene.after - 1]: `x-${a}` }));
    for (const route of routes) {
      for (const view of views) {
        const shown = sceneAt(work, i, route, view);
        words(shown.ask, `${at} 질문`);
        shown.lines.forEach(([, text], n) => words(text, `${at} 대사 ${n + 1}`));
        for (const o of shown.options) {
          words(o.label, `${at} 선택지 ${o.id}`);
          words(o.reaction, `${at} 반응 ${o.id}`);
        }
        if (new Set(shown.options.map(o => o.label)).size !== shown.options.length) found.push(`${at}: 선택지가 겹침`);
        if (work.kind !== 'scale' && new Set(shown.options.map(o => o.reaction)).size !== shown.options.length) found.push(`${at}: 반응이 겹침`);
      }
    }
  });
  for (const [key, r] of Object.entries(work.results)) {
    words(r.title, `결과 ${key} 제목`);
    words(r.copy, `결과 ${key} 카피`);
    art(r.art, `결과 ${key}`);
  }
  return found;
}
