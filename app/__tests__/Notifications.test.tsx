/**
 * 알림함: 종류별 이동, 읽음, 빈 상태·실패.
 *
 * @format
 */

import ReactTestRenderer from 'react-test-renderer';

import App from '../App';
import { tokens } from '../src/api/tokens';
import { targetOf } from '../src/navigation/notificationTargets';

type Reply = { status?: number; body?: unknown };

jest.setTimeout(30_000);

let server: Record<string, (body: any) => Reply>;
let sent: { key: string; body: any }[];
let tree: ReactTestRenderer.ReactTestRenderer;
let list: any[];

const note = (id: number, kind: string, ref_id: string | null = null, read = false) => ({
  id,
  kind,
  ref_id,
  read_at: read ? '2026-12-01T00:00:00Z' : null,
  created_at: '2026-12-01T00:00:00Z',
});
const reads = () => sent.filter(s => s.key === 'POST /notifications/read').map(s => s.body);

beforeEach(async () => {
  jest.useFakeTimers();
  sent = [];
  list = [];
  server = {
    'GET /notifications': () => ({ body: list }),
    'POST /notifications/read': () => ({ status: 204 }),
  };
  await tokens.clear();
  globalThis.fetch = jest.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const req = input instanceof Request ? input : new Request(String(input), init);
    const path = new URL(req.url).pathname.replace('/api/v1', '');
    const text = await req.text();
    const body = text.startsWith('{') ? JSON.parse(text) : text;
    sent.push({ key: `${req.method} ${path}`, body });
    const handler = server[`${req.method} ${path}`];
    const reply = handler ? handler(body) : { status: 404, body: { code: 'NOT_FOUND', message: '' } };
    return new Response(reply.status === 204 ? null : JSON.stringify(reply.body), {
      status: reply.status ?? 200,
      headers: { 'Content-Type': 'application/json' },
    });
  }) as jest.Mock;
});

afterEach(async () => {
  await ReactTestRenderer.act(async () => tree.unmount());
  jest.useRealTimers();
});

async function settle() {
  for (let i = 0; i < 10; i++) {
    await ReactTestRenderer.act(async () => {
      await Promise.resolve();
    });
  }
}
async function open() {
  await tokens.set({ access: 'a', refresh: 'r' });
  await ReactTestRenderer.act(async () => {
    tree = ReactTestRenderer.create(<App />);
  });
  await settle();
}
const find = (test_: (label: string) => boolean) =>
  tree.root.findAll(
    n => typeof n.props.accessibilityLabel === 'string' && test_(n.props.accessibilityLabel) && typeof n.props.onPress === 'function',
  );
async function press(label: string, starts = false) {
  const target = find(l => (starts ? l.startsWith(label) : l === label))[0];
  if (!target) {
    throw new Error(`'${label}' 없음. 화면: ${screen()}`);
  }
  await ReactTestRenderer.act(async () => target.props.onPress());
  await settle();
}
const openBox = () => press('알림', true);
function screen(): string {
  const words: string[] = [];
  const walk = (node: any) => {
    if (typeof node === 'string') {
      words.push(node);
    } else if (Array.isArray(node)) {
      node.forEach(walk);
    } else if (node?.children) {
      node.children.forEach(walk);
    }
  };
  walk(tree.toJSON());
  return words.join('');
}
const selectedTab = () =>
  tree.root.findAll(n => n.props.accessibilityRole === 'tab' && n.props.accessibilityState?.selected)[0]?.props
    .accessibilityLabel;

const TABLE: [string, string][] = [
  ['MATCHED', '매칭'],
  ['CRUSH_MATCHED', '매칭'],
  ['CONTACT_SHARED', '매칭'],
  ['REPORT_READY', '매칭'],
  ['FRIEND_REQUESTED', '친구'],
  ['FRIEND_ACCEPTED', '친구'],
  ['FRIEND_CHAT', '친구'],
  ['FRIEND_REVEALED', '친구'],
  ['INTRO_APPROVAL', '친구'],
  ['INTRO_APPROVED', '친구'],
  ['INTRO_CHANGES_REQUESTED', '친구'],
  ['INTRO_REJECTED', '친구'],
  ['INTRO_CONNECTION', '친구'],
  ['GATHERING_APPLIED', '친구'],
  ['GATHERING_CONFIRMED', '친구'],
  ['GATHERING_DECLINED', '친구'],
  ['GATHERING_CANCELLED', '친구'],
  ['CASE_PUBLIC_REVIEWED', '사연'],
  ['CASE_QUESTION_READY', '사연'],
  ['CASE_RESULT_READY', '사연'],
  ['MODERATION_RESULT', '게시판'],
  ['POST_COMMENT', '게시판'],
  ['COMMENT_REPLY', '게시판'],
  ['SERVICE_ENDING', '홈'],
];

test.each(TABLE)('%s → %s 탭, 읽음 요청을 보낸다', async (kind, tab) => {
  list = [note(1, kind)];
  await open();
  await openBox();
  await press(targetOf(kind, null).title, true);
  expect(selectedTab()).toBe(tab);
  expect(reads()).toEqual([{ ids: [1] }]);
});

test.each(['SANCTIONED', 'APPEAL_DECIDED'])('%s → 내 정보', async kind => {
  list = [note(1, kind)];
  server['GET /me/consents'] = () => ({ body: [] });
  server['GET /me/sanctions'] = () => ({ body: [] });
  await open();
  await openBox();
  await press(targetOf(kind, null).title, true);
  expect(screen()).toContain('동의 관리');
});

test('매칭 알림은 상세까지 간다', async () => {
  list = [note(1, 'MATCHED', '7')];
  await open();
  await openBox();
  await press('새 매칭이 있어요', true);
  expect(sent.some(s => s.key === 'GET /matches/7')).toBe(true);
});

test.each([null, '', 'abc', '-1', '0', '1.5', '7/../1', '99999999999999999999'])(
  'ref_id %p 는 매칭 탭까지만 간다',
  async ref => {
    list = [note(1, 'MATCHED', ref)];
    await open();
    await openBox();
    await press('새 매칭이 있어요', true);
    expect(selectedTab()).toBe('매칭');
  },
);

test.each(['toString', '__proto__', 'constructor', 'NEW_KIND'])('모르는 종류 %s: 읽음 처리만 한다', async kind => {
  list = [note(1, kind, '7')];
  await open();
  await openBox();
  await press('새로운 알림이 있어요', true);
  expect(reads()).toEqual([{ ids: [1] }]);
  expect(screen()).toContain('최근 50개까지 보여요');
  expect(screen()).not.toContain('안 읽음');
});

test('운영자 안전 알림은 이동하지 않는다', async () => {
  list = [note(1, 'CASE_SAFETY_ALERT', '3')];
  await open();
  await openBox();
  await press('안전 확인이 필요한 사연', true);
  expect(reads()).toEqual([{ ids: [1] }]);
  expect(screen()).toContain('최근 50개까지 보여요');
});

test('읽음 요청이 실패해도 이동한다', async () => {
  list = [note(1, 'FRIEND_CHAT')];
  server['POST /notifications/read'] = () => ({ status: 500, body: { code: 'INTERNAL_ERROR', message: '' } });
  await open();
  await openBox();
  await press('새 메시지가 있어요', true);
  expect(selectedTab()).toBe('친구');
});

test('모두 읽음: ids null 을 보내고 표시와 버튼이 사라진다', async () => {
  list = [note(1, 'MATCHED'), note(2, 'FRIEND_CHAT'), note(3, 'POST_COMMENT', null, true)];
  await open();
  await openBox();
  expect(screen().match(/안 읽음/g)).toHaveLength(2);
  await press('모두 읽음');
  expect(reads()).toEqual([{ ids: null }]);
  expect(screen()).not.toContain('안 읽음');
  expect(find(l => l === '모두 읽음')).toHaveLength(0);
});

test('빈 상태', async () => {
  await open();
  await openBox();
  expect(screen()).toContain('아직 받은 알림이 없어요.');
  expect(find(l => l === '모두 읽음')).toHaveLength(0);
});

test('실패하면 다시 불러올 수 있다', async () => {
  server['GET /notifications'] = () => ({ status: 500, body: { code: 'INTERNAL_ERROR', message: '' } });
  await open();
  await openBox();
  expect(screen()).toContain('알림을 불러오지 못했어요.');
  server['GET /notifications'] = () => ({ body: [note(1, 'MATCHED')] });
  await press('다시 불러오기');
  expect(screen()).toContain('새 매칭이 있어요');
});

test('로그아웃 뒤 다른 계정으로 들어오면 이전 알림이 안 남는다', async () => {
  list = [note(1, 'MATCHED')];
  server['GET /me/consents'] = () => ({ body: [] });
  server['GET /me/sanctions'] = () => ({ body: [] });
  server['POST /auth/logout'] = () => ({ status: 204 });
  server['POST /auth/otp'] = () => ({ status: 202, body: { message: '' } });
  server['POST /auth/verify'] = () => ({ body: { access: 'b', refresh: 's', expires_in: 1800, is_new_user: false } });
  await open();
  expect(screen()).toContain('알림 1');
  await press('내 정보');
  await press('로그아웃');
  list = [];
  server['GET /notifications'] = () => ({ status: 500, body: { code: 'INTERNAL_ERROR', message: '' } });
  const input = async (label: string, text: string) => {
    const field = tree.root.findAll(n => n.props.accessibilityLabel === label && n.props.onChangeText)[0];
    await ReactTestRenderer.act(async () => field.props.onChangeText(text));
  };
  await input('이메일', 'other@example.com');
  await press('인증 코드 받기');
  await input('인증 코드', '123456');
  await press('확인');
  expect(screen()).toContain('오늘은 무엇을 해 볼까요?');
  expect(screen()).not.toContain('알림 1');
  await openBox();
  expect(screen()).not.toContain('새 매칭이 있어요');
});
