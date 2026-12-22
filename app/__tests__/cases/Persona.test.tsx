/**
 * 판정 캐릭터 이름(싸장훈·싸은영·싸문철·싸형욱)과 역할, 이별 고려 안내 카드 (2026-12-22 사용자 결정)
 * @format
 */
import ReactTestRenderer, { act } from 'react-test-renderer';

import { DISCLAIMER } from '../../src/api/cases';
import { ResultView } from '../../src/screens/cases/CaseResult';
import { PERSONA_ROLE, personaLabel } from '../../src/screens/cases/labels';

jest.mock('react-native-safe-area-context', () => require('react-native-safe-area-context/jest/mock').default);

const texts = (tree: ReactTestRenderer.ReactTestRenderer) =>
  tree.root.findAll(n => typeof n.type === 'string' && (n.type as unknown) === 'Text').map(n => [n.props.children].flat().join('')).join('|');
const has = (tree: ReactTestRenderer.ReactTestRenderer, testID: string) => tree.root.findAllByProps({ testID }).length > 0;
async function render(el: React.ReactElement) {
  let tree: ReactTestRenderer.ReactTestRenderer;
  await act(async () => { tree = ReactTestRenderer.create(el); });
  return tree!;
}

const body = { headline: '요약', points: [], advice: '조언', limits: '한계' };
const analyses = [
  { persona_code: 'REALITY', display_name: '싸장훈', body },
  { persona_code: 'MIND', display_name: '싸은영', body },
  { persona_code: 'RESPONSIBILITY', display_name: '싸문철', body },
  { persona_code: 'COACH', display_name: '싸형욱', body },
];
const MESSAGE = '작성자님의 이야기만 놓고 보면, 같은 문제가 반복되고 있고 상대의 행동이 꽤 무겁게 보여요.';
const result = (extra: object = {}) => ({
  id: 1, status: 'COMPLETED', disclaimer: DISCLAIMER, analyses, coaching_status: null,
  verdict: { result: 'SCORED', responsibility_a: 20, responsibility_b: 80, trash_a: 10, limits: '한계', grounds: [], areas: [], rubric_version: 'r1' },
  ...extra,
}) as any;

test('캐릭터 탭에 이름과 역할이 함께 보인다', async () => {
  expect(personaLabel('REALITY', '싸장훈')).toBe('싸장훈 · 현실 판단가');
  expect(Object.keys(PERSONA_ROLE).sort()).toEqual(['COACH', 'MIND', 'REALITY', 'RESPONSIBILITY']);
  const tree = await render(<ResultView r={result()} />);
  const labels = ['REALITY', 'MIND', 'RESPONSIBILITY', 'COACH'].map(c => tree.root.findByProps({ testID: `tab-${c}` }).props.label);
  expect(labels).toEqual(['싸장훈 · 현실 판단가', '싸은영 · 마음 분석가', '싸문철 · 책임 분석가', '싸형욱 · 행동 코치']);
});

test('breakup_advice 가 있으면 "{이름}의 한마디" 카드가 보인다', async () => {
  const tree = await render(<ResultView r={result({ breakup_advice: { persona_code: 'REALITY', display_name: '싸장훈', message: MESSAGE } })} />);
  expect(has(tree, 'breakup-advice')).toBe(true);
  const t = texts(tree);
  expect(t).toContain('싸장훈의 한마디');
  expect(t).toContain(MESSAGE);
});

test('breakup_advice 가 null 이거나 없으면 카드가 없다', async () => {
  for (const extra of [{ breakup_advice: null }, {}]) {
    const tree = await render(<ResultView r={result(extra)} />);
    expect(has(tree, 'breakup-advice')).toBe(false);
    expect(texts(tree)).not.toContain('의 한마디');
  }
});
