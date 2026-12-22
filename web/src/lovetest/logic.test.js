// node --test web/src/lovetest/logic.test.js
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { axisOf, choose, leader, outcome, problems, remainingText, restore, sceneAt, total, turningPoint } from './logic.js';
import { resultText, shareText } from './results.js';
import { wrap } from './card.js';
import { LOVETESTS, WORKS } from './works.js';
import { backdrop, PLACES, PROPS, TIMES } from './backdrop.js';
import { FRONT_IDEAS, MOTION, reactionOf } from './motion.js';
import { MARK_NAMES } from './props.js';

const STORIES = ['marriage', 'empress', 'office-romance'];
const VOTES = ['first-impression', 'cat-butler'];

/** 성향 목록대로 처음부터 끝까지 실제 화면의 선택지에서 고른다. */
function play(work, axes, view = 'W') {
  let picks = [];
  axes.forEach((axis, i) => {
    const option = sceneAt(work, i, picks, view).options.find(o => o.axis === String(axis));
    picks = choose(picks, i, option.id);
  });
  return picks;
}
const ending = (id, axes) => outcome(WORKS[id], play(WORKS[id], [...axes])).key;

test('여섯 작품 모두 빈 문구, 겹친 선택지·반응, 빠진 그림 이름이 없다', () => {
  assert.deepEqual(LOVETESTS.map(t => t.id), ['first-impression', 'cat-butler', 'relationship-balance', ...STORIES]);
  for (const work of Object.values(WORKS)) assert.deepEqual(problems(work), [], work.id);
  assert.deepEqual(Object.values(WORKS).map(total), [8, 8, 12, 10, 10, 10]);
});

test('점검이 빠진 문항·문구·그림을 실제로 잡아낸다', () => {
  const base = WORKS.marriage;
  const broken = { ...base, scenes: base.scenes.slice(1).map((s, i) => (i === 0 ? { ...s, ask: { W: '있음', M: '' }, art: {} } : s)) };
  const text = problems(broken).join('\n');
  assert.match(text, /장면이 9개/);
  assert.match(text, /1번 질문: 문구가 없음 \(M\)/);
  assert.match(text, /1번: 그림 이름/);
});

test('첫인상·집사: 네 가지 결과가 모두 나온다', () => {
  for (const id of VOTES) {
    const axes = Object.keys(WORKS[id].results);
    for (const axis of axes) assert.equal(ending(id, Array(8).fill(axis)), axis);
  }
});

test('동점이면 8번부터 거꾸로 보아 가장 최근 성향, 2위도 같은 규칙', () => {
  const work = WORKS['first-impression'];
  const at = axes => outcome(work, play(work, axes));
  assert.deepEqual(at(['sun', 'sun', 'sun', 'sun', 'watch', 'watch', 'watch', 'watch']), { key: 'watch', second: 'sun' });
  assert.deepEqual(at(['watch', 'watch', 'watch', 'watch', 'sun', 'sun', 'sun', 'sun']), { key: 'sun', second: 'watch' });
  // 마지막이 동점 후보가 아니면 그 앞을 본다
  assert.deepEqual(at(['sun', 'watch', 'sun', 'watch', 'sun', 'humor', 'watch', 'direct']), { key: 'watch', second: 'sun' });
  // 2위 동점(유머·직진 한 번씩)도 최근 쪽
  assert.deepEqual(at(['sun', 'sun', 'sun', 'sun', 'sun', 'sun', 'humor', 'direct']), { key: 'sun', second: 'direct' });
  assert.deepEqual(at(Array(8).fill('sun')), { key: 'sun', second: null });
  assert.equal(leader(['a'], []), null);
});

test('쪽지 뒷면은 2위 성향과 실제로 고른 답을 쓴다', () => {
  const work = WORKS['first-impression'];
  const r = resultText(work, play(work, ['watch', 'watch', 'watch', 'watch', 'watch', 'humor', 'humor', 'watch']), 'W');
  assert.equal(r.back.text, '말수가 적은 줄 알았는데 둘만 남으니까 은근히 웃기더라.');
  assert.match(r.back.quote, /우리 벌써 주방 고정인가요/);
  assert.equal(resultText(work, play(work, Array(8).fill('sun')), 'W').back.quote, '');
  for (const [first, result] of Object.entries(work.results)) {
    assert.deepEqual(Object.keys(result.back).sort(), Object.keys(work.results).filter(k => k !== first).sort());
  }
});

/** 채점된 점수(역채점 뒤)로 합계가 sum 이 되게 답한다. */
function scored(points) {
  const work = WORKS['relationship-balance'];
  return play(work, points.map((p, i) => (work.scenes[i].reverse ? 3 - p : p)));
}
const spread = sum => Array.from({ length: 12 }, (_, i) => Math.min(3, Math.max(0, sum - i * 3)));

test('연애 의존도: 구간 경계와 역채점', () => {
  const work = WORKS['relationship-balance'];
  assert.deepEqual(work.scenes.map((s, i) => (s.reverse ? i + 1 : 0)).filter(Boolean), [4, 6, 8]);
  const expected = { 0: 'own', 8: 'own', 9: 'tune', 17: 'tune', 18: 'charge', 26: 'charge', 27: 'check', 36: 'check' };
  for (const [sum, key] of Object.entries(expected)) {
    const found = outcome(work, scored(spread(Number(sum))));
    assert.equal(found.sum, Number(sum));
    assert.equal(found.key, key);
  }
  // 전부 ‘거의 없다’면 역채점 3문항이 3점씩이다
  assert.equal(outcome(work, play(work, Array(12).fill(0))).sum, 9);
  assert.deepEqual(outcome(work, play(work, Array(12).fill(0))).areas, { contact: 3, plan: 3, choice: 3 });
});

test('연애 의존도: 공동 1위는 함께, 0점이면 루틴 문구, 공유에는 수치와 응답이 없다', () => {
  const work = WORKS['relationship-balance'];
  const tie = resultText(work, scored(spread(36)), 'W');
  assert.deepEqual(tie.tries.map(t => t.key), ['contact', 'plan', 'choice']);
  const one = scored(work.scenes.map(s => (s.area === 'plan' ? 2 : 0)));
  assert.deepEqual(resultText(work, one, 'W').tries.map(t => t.key), ['plan']);
  const zero = resultText(work, scored(spread(0)), 'W');
  assert.deepEqual(zero.tries, []);
  assert.equal(zero.word, '지금 잘 지키고 있는 내 루틴 하나를 떠올려 보세요.');
  const shared = shareText(work, tie).replace('[나는 쏠로싸피]', '');
  assert.doesNotMatch(shared, /\d|거의|자주|가끔|연락|일정|결정/);
});

test('이야기 3종: 다섯 결말과 마지막 선택 우선', () => {
  for (const id of STORIES) {
    assert.equal(ending(id, 'AAAAAAAAAB'), '1');
    assert.equal(ending(id, 'BBBBBBBBBA'), '2');
    assert.equal(ending(id, 'CCCCCCCCCA'), '3');
    assert.equal(ending(id, 'ABCABCABCA'), '4');
    assert.equal(ending(id, 'ABCABCABCB'), '4');
    for (const route of ['AAAAAAAAAC', 'BBBBBBBBBC', 'ABCABCABCC']) assert.equal(ending(id, route), '5');
    assert.equal(ending(id, 'AAAABBBBCB'), '2');
    assert.equal(ending(id, 'AAAABBBBCA'), '1');
    // A·C 동점에 마지막이 B: 9장부터 거꾸로 찾는다
    assert.equal(ending(id, 'CCCCAAAABB'), '1');
    assert.equal(ending(id, 'AAAACCCCBB'), '3');
  }
});

test('3장과 6장의 아홉 조합이 각각 5장과 8장의 대사와 선택지를 바꾼다', () => {
  for (const id of STORIES) {
    const work = WORKS[id];
    for (const view of work.views ? ['W', 'M'] : ['W']) {
      const fives = new Set();
      const eights = new Set();
      for (const three of 'ABC') {
        for (const six of 'ABC') {
          const picks = play(work, ['A', 'A', three, 'A', 'A', six, 'A'], view);
          for (const [index, from, seen] of [[4, three, fives], [7, six, eights]]) {
            const scene = sceneAt(work, index, picks, view);
            assert.equal(scene.options.length, 3);
            assert.deepEqual(scene.options.filter(o => o.id.endsWith('-later')).map(o => o.axis), [from]);
            seen.add(JSON.stringify([scene.lines, scene.options.map(o => o.label)]));
          }
        }
      }
      assert.equal(fives.size, 3);
      assert.equal(eights.size, 3);
    }
  }
});

test('앞 답을 바꾸면 그 뒤 기록과 변형이 사라지고, 같은 답이면 남는다', () => {
  const work = WORKS.marriage;
  const picks = play(work, [...'AAAAAAAAAA']);
  assert.equal(picks[4], 'marriage-05-A-later');
  assert.equal(choose(picks, 2, picks[2]), picks);
  const changed = choose(picks, 2, 'marriage-03-B');
  assert.deepEqual(changed, ['marriage-01-A', 'marriage-02-A', 'marriage-03-B']);
  const five = sceneAt(work, 4, changed, 'W');
  assert.ok(five.options.some(o => o.label.includes('지난번 그 노래')));
  assert.ok(!five.options.some(o => o.label.includes('대타')));
  assert.equal(outcome(work, changed), null);
});

test('저장된 기록: 다른 작품·없는 선택·맞지 않는 변형은 버린다', () => {
  const work = WORKS.marriage;
  const picks = play(work, [...'AAAAAAAAAA']);
  assert.deepEqual(restore(work, { view: 'M', name: '가나', picks, step: 9, done: true }), { view: 'M', name: '가나', picks, step: 9, done: true });
  assert.equal(restore(work, { picks: play(WORKS.empress, [...'AAA']), step: 2 }).picks.length, 0);
  const wrong = ['marriage-01-A', 'marriage-02-A', 'marriage-03-B', 'marriage-04-A', 'marriage-05-A-later', 'marriage-06-A'];
  const kept = restore(work, { picks: wrong, step: 6, done: true });
  assert.equal(kept.picks.length, 4);
  assert.equal(kept.step, 4);
  assert.equal(kept.done, false);
  for (const bad of [null, 3, 'x', {}, { picks: 'abc' }, { picks: [null], step: -3, view: 'Z', name: 7 }]) {
    assert.deepEqual(restore(work, bad), { view: 'W', name: '', picks: [], step: 0, done: false });
  }
  assert.equal(restore(WORKS.empress, { view: 'M', picks: [] }).view, 'W');
});

test('27개 대표 결과와 후일담·회수 대사가 비지 않고, 해설은 두 줄이다', () => {
  let results = 0;
  for (const work of Object.values(WORKS)) results += Object.keys(work.results).length;
  assert.equal(results, 27);
  for (const id of STORIES) {
    const work = WORKS[id];
    for (const view of work.views ? ['W', 'M'] : ['W']) {
      const seen = new Set();
      for (const body of ['AAAAAAAAA', 'BBBBBBBBB', 'CCCCCCCCC', 'ABCABCABC']) {
        for (const last of 'ABC') {
          const r = resultText(work, play(work, [...body, last], view), view);
          assert.equal(r.notes.length, 2);
          for (const text of [r.title, r.copy, r.word, ...r.epilogue, ...r.notes]) assert.ok(text && !/undefined|\[object/.test(text), `${id} ${body}${last}`);
          assert.equal(r.epilogue.length, 2);
          seen.add(r.epilogue.join());
          assert.equal(turningPoint(r.found), last === 'C' ? 9 : 5);
        }
      }
      assert.equal(seen.size, 8 + 3); // 엔딩 1~4 × 마지막 A/B, 엔딩 5 × 3장 선택
    }
  }
});

test('버튼 순서는 장면마다 바뀌어 같은 성향이 늘 같은 자리에 오지 않는다', () => {
  for (const id of [...STORIES, ...VOTES]) {
    const work = WORKS[id];
    const axis = Object.keys(work.scenes[0].options)[0];
    const places = work.scenes.map((_, i) => sceneAt(work, i, play(work, Array(i).fill(axis)), 'W').options.findIndex(o => o.axis === axis));
    assert.equal(new Set(places).size, Object.keys(work.scenes[0].options).length);
  }
  assert.equal(axisOf('office-romance-05-A-later'), 'A');
});

test('남은 수 표시', () => {
  assert.equal(remainingText(WORKS['cat-butler'], 0), '8개 남았어요');
  assert.equal(remainingText(WORKS['cat-butler'], 7), '마지막 질문이에요');
  assert.equal(remainingText(WORKS.empress, 2), '8장면 남았어요');
});

test('카드 글은 낱말로 나누고 긴 낱말만 자른다', () => {
  assert.deepEqual(wrap(s => s.length, '가나 다라 마바사아자', 5), ['가나 다라', '마바사아자']);
  assert.deepEqual(wrap(s => s.length, '가나다라마바사', 3), ['가나다', '라마바', '사']);
});

test('이어지는 장면은 장소·소품, 움직임, 카메라, 질문 직전의 순간이 모두 다르다', () => {
  let scenes = 0;
  for (const work of Object.values(WORKS)) {
    const { cover, scenes: list, results } = MOTION[work.id];
    assert.equal(list.length, total(work), work.id);
    assert.equal(results.length, Object.keys(work.results).length, work.id);
    scenes += list.length;
    [cover, ...list].forEach((now, i, all) => {
      if (!i) return;
      const before = all[i - 1];
      const where = `${work.id} ${i}번`;
      assert.notEqual(`${now.place} ${now.prop}`, `${before.place} ${before.prop}`, `${where} 배경`);
      for (const key of ['fx', 'cam', 'beat']) assert.notEqual(now[key], before[key], `${where} ${key}`);
    });
  }
  assert.equal(scenes, 58);
});

test('91개 배경이 모두 다르고, 연출에 쓴 이름이 배경·스타일에 실제로 있다', () => {
  const css = readFileSync(new URL('./stage.css', import.meta.url), 'utf8');
  const code = readFileSync(new URL('./scene.js', import.meta.url), 'utf8');
  const drawn = new Map();
  for (const [id, { cover, scenes, results }] of Object.entries(MOTION)) {
    [cover, ...scenes, ...results].forEach((stage, i) => {
      const where = `${id} ${i}`;
      assert.ok(PLACES.includes(stage.place) && TIMES.includes(stage.time) && PROPS.includes(stage.prop), where);
      const picture = backdrop(stage);
      assert.doesNotMatch(picture, /undefined|NaN/, where);
      assert.ok(!drawn.has(picture), `${where} = ${drawn.get(picture)}`);
      drawn.set(picture, where);
      assert.ok(css.includes(`[data-fx=${stage.fx}]`) && new RegExp(`\\b${stage.fx}: \\d`).test(code), `${where} ${stage.fx}`);
      assert.ok(css.includes(`[data-cam=${stage.cam}]`), `${where} ${stage.cam}`);
      if (i > 0 && i <= scenes.length) assert.ok(stage.beat === 'paw' || css.includes(`[data-beat=${stage.beat}]`), `${where} ${stage.beat}`);
      assert.ok(stage.about);
    });
  }
  assert.equal(drawn.size, 91);
});

test('그림마다 제 연출이 붙고, 모든 선택에 반응 표시가 있다', () => {
  for (const work of Object.values(WORKS)) {
    const m = MOTION[work.id];
    assert.equal(work.cover.stage, m.cover);
    work.scenes.forEach((scene, i) => {
      assert.equal(scene.art.stage, m.scenes[i]);
      for (const option of sceneAt(work, i, play(work, Array(i).fill(Object.values(work.scenes[0].options)[0]?.axis ?? Object.keys(work.scenes[0].options)[0])), 'W').options) {
        assert.ok(MARK_NAMES.includes(reactionOf(work.id, i, option.axis)), option.id);
      }
    });
    assert.deepEqual(new Set(Object.values(work.results).map(r => r.art.stage)), new Set(m.results));
  }
  const names = Object.values(WORKS).flatMap(w => w.scenes.map(s => s.art.src));
  for (const name of Object.keys(FRONT_IDEAS)) assert.ok(names.includes(`assets/lovetest/${name}.webp`), name);
});
