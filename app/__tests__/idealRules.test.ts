import { allPicks, allRows, fromRows, toRows } from '../src/idealRules';

const SMOKING = ['NON', 'SOMETIMES', 'YES'];
const LIFE = ['MORNING', 'FLEX', 'NIGHT'];

test('5단계: 있는 값에는 고른 단계, 없는 값에는 그에 맞는 단계', () => {
  expect(toRows('SMOKING', SMOKING, 'PREFER').map(r => [r.value_code, r.level])).toEqual([
    ['SOMETIMES', 'PREFER'],
    ['YES', 'PREFER'],
    ['NON', 'NEUTRAL'],
  ]);
  expect(toRows('SMOKING', SMOKING, 'DISLIKE').map(r => r.level)).toEqual(['DISLIKE', 'DISLIKE', 'PREFER']);
  expect(toRows('SMOKING', SMOKING, 'NEUTRAL')).toEqual([]); // 상관없음은 보내지 않는다
  expect(toRows('SMOKING', SMOKING, null)).toEqual([]);
});

test('원하는 값 하나: 고른 값 선호, 이웃 상관없음, 먼 값 비선호', () => {
  expect(toRows('LIFE_PATTERN', LIFE, 'MORNING').map(r => r.level)).toEqual(['PREFER', 'NEUTRAL', 'DISLIKE']);
  expect(toRows('LIFE_PATTERN', LIFE, 'FLEX').map(r => r.level)).toEqual(['NEUTRAL', 'PREFER', 'NEUTRAL']);
});

test('여러 개(종교): 고른 것만 선호, 안 고르면 상관없음', () => {
  const codes = ['NONE', 'CHRISTIAN', 'CATHOLIC', 'BUDDHIST', 'OTHER'];
  expect(toRows('RELIGION', codes, []).length).toBe(0);
  const rows = toRows('RELIGION', codes, ['BUDDHIST']);
  expect(rows.filter(r => r.level === 'PREFER').map(r => r.value_code)).toEqual(['BUDDHIST']);
  expect(fromRows('RELIGION', codes, rows)).toEqual(['BUDDHIST']);
});

test('저장한 행을 다시 읽으면 같은 선택이 된다', () => {
  const factors = [
    { code: 'SMOKING', options: SMOKING.map(code => ({ code })) },
    { code: 'LIFE_PATTERN', options: LIFE.map(code => ({ code })) },
  ];
  const picks = { SMOKING: 'EXCLUDE', LIFE_PATTERN: 'NIGHT' };
  expect(allPicks(factors, allRows(factors, picks))).toEqual(picks);
});
