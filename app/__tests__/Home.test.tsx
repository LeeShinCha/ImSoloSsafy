/**
 * 공통 홈·머리줄·내 정보 흐름. App.test.tsx 의 가짜 서버 방식을 따른다.
 *
 * @format
 */

import ReactTestRenderer from 'react-test-renderer';
import { AppState } from 'react-native';

import App from '../App';
import { ERROR_MESSAGES } from '../src/api/errors';
import { tokens } from '../src/api/tokens';

type Reply = { status?: number; body?: unknown };

jest.setTimeout(30_000);

let server: Record<string, (body: any) => Reply>;
let sent: string[];
let tree: ReactTestRenderer.ReactTestRenderer;

const CARDS = {
  연애: '연애, 내 성향을 알아보고 이상형을 찾아보세요.',
  친구: '친구, 관심사가 맞는 친구를 만나 보세요.',
  시시비비: '시시비비, 관계를 돌아보고 서로의 입장을 이해해 보세요.',
  게시판: '게시판, 익명으로 이야기를 나눠 보세요.',
};
const SETTINGS = {
  mode: 'MATCHING',
  paused: false,
  want_genders: ['FEMALE'],
  age_min: null,
  age_max: null,
  match_campuses: [],
  exclude_same_class: true,
  opted_in_at: null,
  missing: [],
};
const notes = (unread: number, read = 0) =>
  Array.from({ length: unread + read }, (_, i) => ({
    id: i + 1,
    kind: 'MATCHED',
    ref_id: '7',
    read_at: i < unread ? null : '2026-12-01T00:00:00Z',
    created_at: '2026-12-01T00:00:00Z',
  }));

beforeEach(async () => {
  jest.useFakeTimers();
  (AppState.addEventListener as jest.Mock).mockClear();
  sent = [];
  server = {};
  await tokens.clear();
  globalThis.fetch = jest.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const req = input instanceof Request ? input : new Request(String(input), init);
    const path = new URL(req.url).pathname.replace('/api/v1', '');
    const text = await req.text();
    sent.push(`${req.method} ${path}`);
    const handler = server[`${req.method} ${path}`];
    const reply = handler
      ? handler(text.startsWith('{') ? JSON.parse(text) : text)
      : { status: 404, body: { code: 'NOT_FOUND', message: '' } };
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
const find = (label: string) =>
  tree.root.findAll(n => n.props.accessibilityLabel === label && typeof n.props.onPress === 'function');
async function press(label: string) {
  const target = find(label)[0];
  if (!target) {
    throw new Error(`'${label}' 없음. 화면: ${screen()}`);
  }
  await ReactTestRenderer.act(async () => target.props.onPress());
  await settle();
}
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

test('로그인하면 홈이 열리고, 조회가 실패해도 카드 4개가 나온다', async () => {
  await open(); // 가짜 서버는 모두 404
  expect(screen()).toContain('오늘은 무엇을 해 볼까요?');
  for (const card of Object.values(CARDS)) {
    expect(find(card).length).toBeGreaterThan(0);
  }
  expect(find('알림').length).toBeGreaterThan(0); // 알림 조회가 실패해도 머리줄은 그대로
  expect(find('내 정보').length).toBeGreaterThan(0);
});

test('홈은 흔적이 남는 API 를 부르지 않고 아무것도 만들지 않는다', async () => {
  await open();
  expect([...sent].sort()).toEqual(['GET /cases/config', 'GET /notifications', 'GET /service-status']);
});

test('서비스 이름과 배너는 서버 값을 쓴다', async () => {
  server['GET /cases/config'] = () => ({ body: { dual_enabled: false, feature_name: '새이름' } });
  server['GET /service-status'] = () => ({
    body: { banner: '곧 서비스가 끝나요', end_at: '2026-12-31T00:00:00Z', phase: 'RUNNING' },
  });
  await open();
  expect(screen()).toContain('곧 서비스가 끝나요');
  expect(screen()).toContain('새이름');
});

test.each(['ENDED', 'PURGE'])('%s: 홈은 종료 안내만 보이고 서비스 카드가 없다', async phase => {
  server['GET /service-status'] = () => ({
    body: { banner: null, end_at: '2026-12-31T00:00:00Z', phase, write_locked: true },
  });
  await open();
  expect(screen()).toContain('서비스가 종료되었어요');
  for (const card of Object.values(CARDS)) {
    expect(find(card)).toHaveLength(0);
  }
});

test.each(['테스트', '추천', '매칭', '친구', '게시판', '사연'])('종료 뒤 %s 탭은 종료 안내를 보여 준다', async tab => {
  const ended = { status: 410, body: { code: 'SERVICE_ENDED', message: '서비스가 종료되었어요' } };
  server = new Proxy({} as typeof server, {
    get: (_, key) =>
      key === 'GET /service-status'
        ? () => ({ body: { banner: null, end_at: '2026-12-31T00:00:00Z', phase: 'ENDED', write_locked: true } })
        : () => ended,
  });
  await open();
  await press(tab);
  expect(screen()).toContain('서비스가 종료되었어요');
});

test.each([
  [CARDS.연애, '테스트'],
  [CARDS.친구, '친구'],
  [CARDS.시시비비, '사연'],
  [CARDS.게시판, '게시판'],
])('카드 %s → %s 탭, 머리줄로 홈에 돌아온다', async (card, tab) => {
  await open();
  await press(card);
  const selected = find(tab).find(n => n.props.accessibilityRole === 'tab');
  expect(selected?.props.accessibilityState.selected).toBe(true);
  await press('나는 쏠로싸피, 홈으로');
  expect(screen()).toContain('오늘은 무엇을 해 볼까요?');
});

test('안 읽은 수: 탭이 바뀔 때와 앱이 앞으로 올 때 다시 센다', async () => {
  let list = notes(3, 2);
  server['GET /notifications'] = () => ({ body: list });
  await open();
  expect(screen()).toContain('알림 3');
  list = notes(4);
  await press('친구');
  expect(screen()).toContain('알림 4');
  list = notes(50);
  const listeners = (AppState.addEventListener as jest.Mock).mock.calls;
  await ReactTestRenderer.act(async () => {
    listeners.filter(c => c[0] === 'change').forEach(c => c[1]('active'));
  });
  await settle();
  expect(screen()).toContain('알림 50+');
  server['GET /notifications'] = () => ({ status: 500, body: { code: 'INTERNAL_ERROR', message: '' } });
  await press('테스트');
  expect(screen()).not.toContain('알림 50');
  expect(find('알림').length).toBeGreaterThan(0);
});

test('이용 제한 중(match-settings 403)에도 내 정보가 열리고 탈퇴·동의 철회가 보인다', async () => {
  server['GET /me/consents'] = () => ({
    body: [{ kind: 'PHOTO_PROCESSING', required: false, agreed: true, needs_renewal: false }],
  });
  server['GET /me/sanctions'] = () => ({ body: [{ id: 1, active: true, reason: '도배', ends_at: null }] });
  server['GET /me/match-settings'] = () => ({ status: 403, body: { code: 'SANCTIONED', message: '' } });
  await open();
  await press('내 정보');
  expect(screen()).toContain('도배');
  expect(screen()).toContain('매칭: 지금은 확인할 수 없어요');
  expect(find('매칭 참여하기')).toHaveLength(0);
  expect(find('탈퇴').length).toBeGreaterThan(0);
  expect(find('동의 철회: 사진 처리와 검수').length).toBeGreaterThan(0);
});

test('커플을 고르면 화면을 유지한 채 매칭 상태를 다시 읽는다', async () => {
  let mode = 'MATCHING';
  server['GET /me/consents'] = () => ({ body: [] });
  server['GET /me/sanctions'] = () => ({ body: [] });
  server['GET /me/match-settings'] = () => ({ body: { ...SETTINGS, mode } });
  server['GET /me/relationship'] = () => ({ body: { status: 'SOLO' } });
  server['POST /me/relationship'] = body => {
    mode = 'TEST_ONLY';
    return { body };
  };
  await open();
  await press('내 정보');
  expect(screen()).toContain('매칭: 참여 중');
  expect(screen()).toContain('커플을 고르면 연애 추천 참여도 꺼져요');
  sent = [];
  await press('커플');
  expect(screen()).toContain('매칭: 참여 안 함');
  expect(sent).toEqual(['POST /me/relationship', 'GET /me/match-settings']);
});

test('커플은 추천에 참여할 수 없다는 문구가 있다', () => {
  expect(ERROR_MESSAGES.COUPLE_CANNOT_MATCH).toContain('연애 상태를 바꿔 주세요');
});
