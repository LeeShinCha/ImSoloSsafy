/**
 * 재동의 화면: 동의 버튼 전에 진행 중 비교 종료 안내가 보인다 (Astra 6차)
 * @format
 */
import ReactTestRenderer, { act } from 'react-test-renderer';

import { ConsentState } from '../../src/api/cases';
import { ConsentCard } from '../../src/screens/cases/Consent';

const NOTICE = {
  title: 't', purpose: 'p', items: ['i'], masking: 'm', recipient: 'r', country: 'c', transfer_time_method: 'x',
  period: 'pe', retention: 're', refusal: 'rf', withdrawal: 'w',
};
const st = (o: Partial<ConsentState>): ConsentState => ({
  kind: 'CASE_AI_PROCESSING', current_version: 'v2', notice: NOTICE, agreed: false, agreed_version: null, agreed_at: null, ...o,
});
const WARN = '다시 동의하면, 이미 진술을 제출한 진행 중 비교는 종료되고 상대 진술과 비교 결과가 삭제될 수 있어요.';

async function render(state: ConsentState) {
  let tree: ReactTestRenderer.ReactTestRenderer;
  await act(async () => { tree = ReactTestRenderer.create(<ConsentCard st={state} checked={false} onToggle={() => {}} testPrefix="c" />); });
  return tree!;
}
const texts = (t: ReactTestRenderer.ReactTestRenderer) =>
  t.root.findAll(n => (n.type as unknown) === 'Text').map(n => [n.props.children].flat().join(''));

test('재동의(옛 버전 동의가 있음): 경고가 동의 버튼보다 먼저 나온다', async () => {
  const t = await render(st({ agreed_version: 'v1' }));
  const all = texts(t);
  expect(all).toContain(WARN);
  expect(all.indexOf(WARN)).toBeLessThan(all.indexOf('위 내용을 읽었고 동의해요'));
  expect(t.root.findAllByProps({ testID: 'c-reconsent-warning' }).length).toBeGreaterThan(0);
});

test('처음 동의이거나 이미 동의한 상태이면 경고가 없다', async () => {
  expect(texts(await render(st({}))).join('|')).not.toContain('다시 동의하면');
  expect(texts(await render(st({ agreed: true, agreed_version: 'v2', agreed_at: '2026-12-22T00:00:00Z' }))).join('|')).not.toContain('다시 동의하면');
});

test('공개 동의(CASE_PUBLIC) 재동의에는 비교 종료 경고를 붙이지 않는다', async () => {
  expect(texts(await render(st({ kind: 'CASE_PUBLIC', agreed_version: 'v1' }))).join('|')).not.toContain('다시 동의하면');
});
