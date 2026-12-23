/**
 * 판정 기준 r1 결과 화면: 책임 비중 문구 구간, '내 행동 돌아보기', r0-draft 예전 표시
 * @format
 */
import ReactTestRenderer, { act } from 'react-test-renderer';

import { DISCLAIMER } from '../../src/api/cases';
import { ResultView } from '../../src/screens/cases/CaseResult';
import { AREA_LABEL, AREA_ORDER, isLegacyRubric, responsibilityText, selfScoreText } from '../../src/screens/cases/labels';

jest.mock('react-native-safe-area-context', () => require('react-native-safe-area-context/jest/mock').default);

const texts = (tree: ReactTestRenderer.ReactTestRenderer) =>
  tree.root.findAll(n => typeof n.type === 'string' && (n.type as unknown) === 'Text').map(n => [n.props.children].flat().join('')).join('|');
const has = (tree: ReactTestRenderer.ReactTestRenderer, testID: string) => tree.root.findAllByProps({ testID }).length > 0;
async function render(el: React.ReactElement) {
  let tree: ReactTestRenderer.ReactTestRenderer;
  await act(async () => { tree = ReactTestRenderer.create(el); });
  return tree!;
}

const grounds = [
  { text: '약속 시간에 늦었어요', basis: 'STATED', ref: 'S:event', quote: '약속 시간에 30분 늦었고' },
  { text: '사과 없이 화를 냈어요', basis: 'STATED', ref: 'S:event', quote: '사과 없이 화를 냈어요' },
  { text: '추정', basis: 'INFERRED', ref: null, quote: null },
];
const areas = AREA_ORDER.map(a => ({ area: a, assessable: a === 'ACTUAL_BEHAVIOR' || a === 'COMMUNICATION', ground_idx: a === 'ACTUAL_BEHAVIOR' ? [0] : a === 'COMMUNICATION' ? [1] : [] }));
const result = (verdict: object) => ({
  id: 1, status: 'COMPLETED', disclaimer: DISCLAIMER, analyses: [], coaching_status: null,
  verdict: { result: 'SCORED', responsibility_a: 60, responsibility_b: 40, trash_a: 30, self_ground_idx: [0], limits: '약속의 예외 조건은 확인되지 않았어요.', grounds, areas, rubric_version: 'r1', ...verdict },
}) as any;

test('책임 비중 문구: 50~55 / 60~65 / 70~80 / 85~90 구간', () => {
  expect(responsibilityText(50, 50)).toBe('이 사건에서 두 사람의 책임 비중이 비슷해 보여요.');
  expect(responsibilityText(55, 45)).toBe('이 사건에서 두 사람의 책임 비중이 비슷해 보여요.');
  expect(responsibilityText(45, 55)).toBe('이 사건에서 두 사람의 책임 비중이 비슷해 보여요.');
  expect(responsibilityText(60, 40)).toBe('이 사건에서 A 쪽 책임 비중이 조금 더 커 보여요.');
  expect(responsibilityText(35, 65)).toBe('이 사건에서 B 쪽 책임 비중이 조금 더 커 보여요.');
  expect(responsibilityText(70, 30)).toBe('이 사건에서 A 쪽 책임 비중이 더 커 보여요.');
  expect(responsibilityText(20, 80)).toBe('이 사건에서 B 쪽 책임 비중이 더 커 보여요.');
  expect(responsibilityText(85, 15)).toBe('작성자의 진술을 기준으로, 이 사건의 주된 책임은 A 쪽에 있어 보여요.');
  expect(responsibilityText(10, 90)).toBe('작성자의 진술을 기준으로, 이 사건의 주된 책임은 B 쪽에 있어 보여요.');
});

test('내 행동 돌아보기 구간: 0 / 1~29 / 30~59 / 60~79 / 80~100', () => {
  expect(selfScoreText(0)).toBe('이 사연의 진술에서 개선이 필요한 행동은 드러나지 않았어요.');
  for (const n of [1, 20, 29]) expect(selfScoreText(n)).toBe('가볍게 돌아볼 행동이 있어요.');
  for (const n of [30, 50, 59]) expect(selfScoreText(n)).toBe('바꿔 볼 만한 행동이 있어요.');
  for (const n of [60, 65, 79]) expect(selfScoreText(n)).toBe('우선 돌아볼 행동이 있어요.');
  for (const n of [80, 90, 100]) expect(selfScoreText(n)).toBe('같은 행동이 반복되지 않도록 구체적인 변화를 계획해 보세요.');
});

test('영역 이름 9개가 서버 코드 순서대로 있다', () => {
  expect(AREA_ORDER).toHaveLength(9);
  expect(AREA_ORDER.every(a => !!AREA_LABEL[a])).toBe(true);
  expect(AREA_LABEL.PARTNER_RESPONSE).toContain('A가 전한');
});

test('r1 결과: 문구 + 내 행동 돌아보기 + 행동 근거 + 고정 안내, 예전 "내 지수"는 없다', async () => {
  const tree = await render(<ResultView r={result({})} />);
  const t = texts(tree);
  expect(t).toContain('이 사건에서 A 쪽 책임 비중이 조금 더 커 보여요.');
  expect(t).toContain('내 행동 돌아보기');
  expect(t).toContain('30점');
  expect(t).toContain('바꿔 볼 만한 행동이 있어요.');
  expect(has(tree, 'self-score-grounds')).toBe(true);
  expect(t).toContain('“약속 시간에 30분 늦었고”'); // 본인 행동 근거
  const near = tree.root.findByProps({ testID: 'self-score-grounds' }).findAll(n => (n.type as unknown) === 'Text').map(n => [n.props.children].flat().join('')).join('|');
  expect(near).toContain('“약속 시간에 30분 늦었고”');
  expect(near).not.toContain('“사과 없이 화를 냈어요”'); // 점수 옆에는 본인 행동 근거 번호만
  expect(t).not.toContain('내 지수');
  expect(t).toContain('실제 행동');
  expect(t).toContain('약속의 예외 조건은 확인되지 않았어요.');
});

test('내 행동 돌아보기: 상대(B)의 행동은 실제 행동 영역 근거여도 이 카드에 나오지 않고, 번호가 없으면 근거 묶음을 숨긴다', async () => {
  const mine = { text: '내가 소리를 높였어요', basis: 'STATED', ref: 'S:own_view', quote: '저도 소리를 높였어요' };
  const theirs = { text: 'B가 약속을 잊고 친구들과 모임에 갔어요', basis: 'STATED', ref: 'S:event', quote: '약속을 잊고 친구들 모임에 갔어요' };
  const both = AREA_ORDER.map(a => ({ area: a, assessable: a === 'ACTUAL_BEHAVIOR', ground_idx: a === 'ACTUAL_BEHAVIOR' ? [0, 1] : [] }));
  const near = (tree: ReactTestRenderer.ReactTestRenderer) =>
    tree.root.findByProps({ testID: 'self-score' }).findAll(n => (n.type as unknown) === 'Text').map(n => [n.props.children].flat().join('')).join('|');
  const tree = await render(<ResultView r={result({ grounds: [theirs, mine], areas: both, self_ground_idx: [1] })} />);
  expect(near(tree)).toContain('“저도 소리를 높였어요”');
  expect(near(tree)).not.toContain('모임');
  for (const self_ground_idx of [[], undefined]) { // 옛 판정·점수 0: 영역 근거나 전체 진술로 대신하지 않는다
    const empty = await render(<ResultView r={result({ grounds: [theirs, mine], areas: both, self_ground_idx })} />);
    expect(has(empty, 'self-score')).toBe(true);
    expect(has(empty, 'self-score-grounds')).toBe(false);
    expect(near(empty)).not.toContain('모임');
  }
});

test('r1 결과: 본인 점수가 없으면 카드를 그리지 않고, 보류에는 점수·문구가 없다', async () => {
  const none = await render(<ResultView r={result({ trash_a: null })} />);
  expect(has(none, 'self-score')).toBe(false);
  const deferred = await render(<ResultView r={{ ...result({ result: 'DEFERRED', responsibility_a: null, responsibility_b: null, trash_a: null }), status: 'DEFERRED' }} />);
  expect(has(deferred, 'deferred')).toBe(true);
  expect(has(deferred, 'responsibility')).toBe(false);
  expect(has(deferred, 'self-score')).toBe(false);
});

test('r0-draft(또는 버전 없음) 결과는 예전 표시를 그대로 쓴다', async () => {
  expect(isLegacyRubric('r0-draft')).toBe(true);
  expect(isLegacyRubric(null)).toBe(true);
  expect(isLegacyRubric(undefined)).toBe(true);
  expect(isLegacyRubric('r1')).toBe(false);
  expect(isLegacyRubric('r2')).toBe(false);
  expect(isLegacyRubric('r3')).toBe(true); // 모르는 버전은 새 표시를 쓰지 않는다
  for (const rubric_version of ['r0-draft', undefined]) {
    const tree = await render(<ResultView r={result({ rubric_version, responsibility_a: 40, responsibility_b: 60, trash_a: 35 })} />);
    const t = texts(tree);
    expect(t).toContain('A(나) 40%');
    expect(t).toContain('내 지수: 35점');
    expect(t).not.toContain('내 행동 돌아보기');
    expect(t).not.toContain('책임 비중이');
  }
});

test('예전 기준 결과: 위의 판정단이 이미 보여 준 숫자는 되풀이하지 않고, 점수의 뜻은 남긴다', async () => {
  const old = { rubric_version: 'r0-draft', responsibility_a: 45, responsibility_b: 55, trash_a: 34 };
  const web = await render(<ResultView r={result(old)} judgesAbove />);
  expect(has(web, 'responsibility')).toBe(false);
  expect(has(web, 'trash-a')).toBe(false);
  expect(texts(web)).not.toMatch(/45%|55%|34점/);
  expect(texts(web)).toContain('나의 행동만 돌아보는 참고 값');

  // 앱처럼 위에 판정단이 없으면 모두 보인다
  const app = await render(<ResultView r={result(old)} />);
  expect(has(app, 'score-guide')).toBe(false);
  for (const shown of ['A(나) 45%', 'B(상대) 55%', '내 지수: 34점', '나의 행동만 돌아보는 참고 값']) expect(texts(app)).toContain(shown);

  // 개인 점수가 없으면 판정단도 숫자를 보여 주지 않으므로 여기서 비율을 보여 준다
  const none = await render(<ResultView r={result({ ...old, trash_a: null })} judgesAbove />);
  expect(has(none, 'responsibility')).toBe(true);
  expect(has(none, 'score-guide')).toBe(false);
  for (const shown of ['A(나) 45%', 'B(상대) 55%']) expect(texts(none)).toContain(shown);
});
