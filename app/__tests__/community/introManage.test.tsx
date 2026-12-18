/**
 * 친구 소개 관리 화면: 당사자 승인·수정 요청(메모)·거절, 연결 요청 수락, 작성자 수정 요청 메모·철회
 * @format
 */
import { Alert } from 'react-native';
import ReactTestRenderer, { act } from 'react-test-renderer';

import { tokens } from '../../src/api/tokens';
import { Stack } from '../../src/community/Stack';
import { IntroManage } from '../../src/screens/friends/IntroManage';

jest.mock('react-native-safe-area-context', () => require('react-native-safe-area-context/jest/mock').default);

type Handler = (method: string, path: string, body: any) => [number, unknown];
const json = (status: number, body: unknown) =>
  new Response(status === 204 ? null : JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });

function serve(handler: Handler) {
  const calls: { method: string; path: string; body: any }[] = [];
  globalThis.fetch = jest.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const req = input instanceof Request ? input : new Request(String(input), init);
    const url = new URL(req.url);
    const path = url.pathname.replace('/api/v1', '') + url.search;
    const text = req.method === 'GET' ? '' : await req.text();
    const body = text ? JSON.parse(text) : undefined;
    calls.push({ method: req.method, path, body });
    const [status, out] = handler(req.method, path, body);
    return json(status, out);
  }) as jest.Mock;
  return calls;
}

const texts = (tree: ReactTestRenderer.ReactTestRenderer) =>
  tree.root.findAll(n => typeof n.type === 'string' && (n.type as unknown) === 'Text').map(n => [n.props.children].flat().join('')).join('|');

const mounted: ReactTestRenderer.ReactTestRenderer[] = [];
afterEach(async () => {
  await act(async () => { mounted.splice(0).forEach(t => t.unmount()); });
});
async function render() {
  let tree: ReactTestRenderer.ReactTestRenderer;
  await act(async () => {
    tree = ReactTestRenderer.create(<Stack initial={{ name: 'M' }} screens={{ M: () => <IntroManage /> }} />);
  });
  await act(async () => {});
  mounted.push(tree!);
  return tree!;
}
const press = async (tree: ReactTestRenderer.ReactTestRenderer, testID: string) => {
  await act(async () => { tree.root.findByProps({ testID }).props.onPress(); });
  await act(async () => {});
};

beforeEach(async () => {
  await tokens.set({ access: 'dev', refresh: '' });
});

const REV = { rev_no: 1, personality: '다정해요', hobbies: null, reason: '편해요', good_match: null, hashtags: ['성실'],
  state: 'PENDING', created_at: '2026-12-18T00:00:00Z' };
const INTRO = { id: 7, subject_id: 'me', purpose: 'FRIEND', relationship: 'CLASSMATE', status: 'PENDING', published: null,
  revisions: [REV] };

test('당사자는 대기 중인 소개를 승인하고 연결 요청을 수락한다', async () => {
  const calls = serve((m, p) => {
    if (p.startsWith('/intros/mine')) return [200, [INTRO]];
    if (p.startsWith('/connections?')) return [200, [{ id: 3, intro_id: 7, requester_id: 'x', message: '안녕', status: 'PENDING', created_at: '' }]];
    return [200, { ...INTRO, status: 'PUBLISHED' }];
  });
  jest.spyOn(Alert, 'alert').mockImplementation(() => {});
  const tree = await render();
  expect(texts(tree)).toContain('나를 소개하는 글이 승인을 기다려요');
  expect(texts(tree)).toContain('“안녕”');
  await press(tree, 'approve-7');
  expect(calls.some(c => c.method === 'POST' && c.path === '/intros/7/revisions/1/approve')).toBe(true);
  await press(tree, 'conn-accept-3');
  expect(calls.some(c => c.method === 'POST' && c.path === '/connections/3/accept')).toBe(true);
});

test('수정 요청은 메모를 함께 보낸다', async () => {
  const calls = serve((m, p) => {
    if (p.startsWith('/intros/mine')) return [200, [INTRO]];
    if (p.startsWith('/connections?')) return [200, []];
    return [200, INTRO];
  });
  const tree = await render();
  await press(tree, 'ask-changes-7');
  await act(async () => { tree.root.findByProps({ testID: 'note-7' }).props.onChangeText('취미를 더 적어 줘'); });
  await press(tree, 'send-changes-7');
  const sent = calls.find(c => c.path === '/intros/7/revisions/1/request-changes');
  expect(sent?.body).toEqual({ note: '취미를 더 적어 줘' });
});

test('작성자는 수정 요청 메모를 보고 철회할 수 있다', async () => {
  const mine = { ...INTRO, revisions: [{ ...REV, state: 'CHANGES_REQUESTED', change_note: '취미 추가' }] };
  const calls = serve((m, p) => {
    if (p.startsWith('/intros/mine')) return [200, [mine]];
    return [200, { ...mine, status: 'WITHDRAWN' }];
  });
  const alert = jest.spyOn(Alert, 'alert').mockImplementation((_t, _m, buttons) => {
    buttons?.find(b => b.style === 'destructive')?.onPress?.();
  });
  const tree = await render();
  await press(tree, 'tab-author');
  expect(texts(tree)).toContain('수정 요청: “취미 추가”');
  await press(tree, 'withdraw-7');
  expect(alert).toHaveBeenCalled();
  expect(calls.some(c => c.method === 'POST' && c.path === '/intros/7/withdraw')).toBe(true);
});
