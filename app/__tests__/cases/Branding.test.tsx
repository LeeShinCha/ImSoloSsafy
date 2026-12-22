/**
 * 사용자 결정 2026-12-22: 서비스 이름(시시비비) 한 곳 관리 · 위험 유형 번호 안내 표시
 * @format
 */
import ReactTestRenderer, { act } from 'react-test-renderer';

import { tokens } from '../../src/api/tokens';
import { Stack } from '../../src/community/Stack';
import { DEFAULT_FEATURE_NAME, featureNameFrom, getFeatureName, rememberFeatureName } from '../../src/screens/cases/branding';
import { CaseHome } from '../../src/screens/cases/CaseHome';
import { SafetyView } from '../../src/screens/cases/CaseSafety';

jest.mock('react-native-safe-area-context', () => require('react-native-safe-area-context/jest/mock').default);

const texts = (tree: ReactTestRenderer.ReactTestRenderer) =>
  tree.root.findAll(n => typeof n.type === 'string' && (n.type as unknown) === 'Text').map(n => [n.props.children].flat().join('')).join('|');
const mounted: ReactTestRenderer.ReactTestRenderer[] = [];
afterEach(async () => { await act(async () => { mounted.splice(0).forEach(t => t.unmount()); }); rememberFeatureName(null); });
async function render(el: React.ReactElement) {
  let tree: ReactTestRenderer.ReactTestRenderer;
  await act(async () => { tree = ReactTestRenderer.create(el); });
  await act(async () => {});
  mounted.push(tree!);
  return tree!;
}
beforeEach(async () => { await tokens.set({ access: 'dev', refresh: '' }); });

const json = (body: unknown) => new Response(JSON.stringify(body), { status: 200, headers: { 'Content-Type': 'application/json' } });

test('서비스 이름: 기본값은 시시비비, 서버 값이 있으면 그 값, 비어 있으면 기본값', () => {
  expect(DEFAULT_FEATURE_NAME).toBe('시시비비');
  expect(featureNameFrom(undefined)).toBe('시시비비');
  expect(featureNameFrom({})).toBe('시시비비');
  expect(featureNameFrom({ feature_name: '  ' })).toBe('시시비비');
  expect(featureNameFrom({ feature_name: '둘의 저울' })).toBe('둘의 저울');
  expect(getFeatureName()).toBe('시시비비');
  expect(rememberFeatureName({ feature_name: '둘의 저울' })).toBe('둘의 저울');
  expect(getFeatureName()).toBe('둘의 저울');
});

test('홈: config 의 feature_name 이 초대 코드 입력 버튼 이름에 반영되고, 없으면 시시비비', async () => {
  const serve = (cfg: unknown) => {
    globalThis.fetch = jest.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const req = input instanceof Request ? input : new Request(String(input), init);
      const p = new URL(req.url).pathname.replace('/api/v1', '');
      return json(p === '/cases/config' ? cfg : p === '/cases/consents' ? [] : []);
    }) as jest.Mock;
  };
  const screens = { CaseHome: () => <CaseHome /> };
  serve({ dual_enabled: true });
  const a = await render(<Stack initial={{ name: 'CaseHome', params: {} }} screens={screens} />);
  expect(texts(a)).toContain('시시비비 초대 코드 입력');
  serve({ dual_enabled: true, feature_name: '둘의 저울' });
  const b = await render(<Stack initial={{ name: 'CaseHome', params: {} }} screens={screens} />);
  await act(async () => { b.update(<Stack initial={{ name: 'CaseHome', params: {} }} screens={screens} />); });
  expect(texts(b)).toContain('둘의 저울 초대 코드 입력');
});

test('안전 안내: 위험 유형 번호 문장은 따로 한 번만 보인다 (guidance 끝에 붙어 와도 중복 없음)', async () => {
  const note = '위험 유형 제 1번, 5번이 확인됐어요. 자세한 내용은 문의해 주세요.';
  const tree = await render(<SafetyView safety={{ guidance: `기본 안내예요. ${note}`, contacts: [{ name: '자살예방상담전화', contact: '109' }], risk_numbers: [1, 5], risk_note: note }} />);
  const t = texts(tree);
  expect(t.split(note).length - 1).toBe(1);
  expect(tree.root.findByProps({ testID: 'safety-risk-note' })).toBeTruthy();
  expect(t).toContain('기본 안내예요.');
  const plain = await render(<SafetyView safety={{ guidance: '기본 안내예요.', contacts: [] }} />);
  expect(plain.root.findAllByProps({ testID: 'safety-risk-note' }).length).toBe(0);
});
