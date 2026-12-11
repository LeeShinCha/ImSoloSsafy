/**
 * 구현점 2·4 화면 스모크 테스트 (fetch 를 가짜로 바꿔 서버 응답을 흉내 낸다)
 * @format
 */
import ReactTestRenderer, { act } from 'react-test-renderer';

import App from '../App';
import { tokens } from '../src/api/tokens';
import { Stack } from '../src/nav/Stack';
import { PostWrite } from '../src/screens/board/PostWrite';
import { Chat } from '../src/screens/friends/Chat';

jest.mock('react-native-safe-area-context', () => require('react-native-safe-area-context/jest/mock').default);

type Handler = (method: string, path: string, body: any) => [number, unknown];
const json = (status: number, body: unknown) =>
  new Response(status === 204 ? null : JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });

function serve(handler: Handler) {
  const calls: string[] = [];
  globalThis.fetch = jest.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const req = input instanceof Request ? input : new Request(String(input), init);
    const url = new URL(req.url);
    const path = url.pathname.replace('/api/v1', '') + url.search;
    const text = req.method === 'GET' ? '' : await req.text();
    calls.push(`${req.method} ${path}`);
    const [status, body] = handler(req.method, path, text ? JSON.parse(text) : undefined);
    return json(status, body);
  }) as jest.Mock;
  return calls;
}

const texts = (tree: ReactTestRenderer.ReactTestRenderer) =>
  tree.root.findAll(n => typeof n.type === 'string' && n.type === 'Text').map(n => [n.props.children].flat().join('')).join('|');

const mounted: ReactTestRenderer.ReactTestRenderer[] = [];
afterEach(async () => {
  await act(async () => {
    mounted.splice(0).forEach(t => t.unmount());
  });
});

async function render(el: React.ReactElement) {
  let tree: ReactTestRenderer.ReactTestRenderer;
  await act(async () => {
    tree = ReactTestRenderer.create(el);
  });
  await act(async () => {});
  mounted.push(tree!);
  return tree!;
}

const press = async (tree: ReactTestRenderer.ReactTestRenderer, testID: string) => {
  await act(async () => {
    tree.root.findByProps({ testID }).props.onPress();
  });
  await act(async () => {});
};

beforeEach(async () => {
  jest.useRealTimers();
  await tokens.set({ access: 'dev', refresh: '' });
});

const card = {
  user_id: 'u2', display_name: '느긋한 수달', bio: '롤 같이 해요', activities: [{ code: 'GAME', label: '게임' }],
  tags: ['롤'], time_slots: [], area: null, campus: 'SEOUL', meet_mode: 'ONLINE', group_size: null, life_pattern: null,
  common_interests: ['게임'], reasons: ['같이 하고 싶은 활동이 같아요'],
};

test('친구 추천 카드에 익명 이름과 추천 이유만 보인다', async () => {
  serve((m, p) => {
    if (p.startsWith('/friends/search')) return [200, { items: [card], next_cursor: null, participation_required: false, relax: [] }];
    if (p === '/activities') return [200, [{ code: 'GAME', label: '게임', first_message: '' }]];
    return [200, []];
  });
  const tree = await render(<App />);
  const t = texts(tree);
  expect(t).toContain('느긋한 수달');
  expect(t).toContain('추천 이유: 같이 하고 싶은 활동이 같아요');
});

test('채팅: 실명 공개 질문 → 동의하면 상대 대기 문구', async () => {
  let agreed = false;
  const calls = serve((m, p) => {
    if (p === '/friends/u2/messages') return [200, [{ id: 1, mine: false, body: '안녕', created_at: new Date().toISOString(), read_at: null }]];
    if (p === '/friends/u2/reveal' && m === 'POST') { agreed = true; return [200, { eligible: true, agreed: true, revealed: false, ask: false }]; }
    if (p === '/friends/u2/reveal') return [200, { eligible: true, agreed, revealed: false, ask: !agreed }];
    return [200, {}];
  });
  const tree = await render(<Stack initial={{ name: 'Chat', params: { userId: 'u2', name: '느긋한 수달' } }} screens={{ Chat: ({ params }) => <Chat params={params} /> }} />);
  expect(tree.root.findAllByProps({ testID: 'reveal-ask' }).length).toBeGreaterThan(0);
  expect(calls).toContain('POST /friends/u2/messages/read');
  await press(tree, 'reveal-agree');
  expect(tree.root.findAllByProps({ testID: 'reveal-wait' }).length).toBeGreaterThan(0);
  expect(texts(tree)).not.toContain('실명 공개에 동의');
});

test('글쓰기: 수정 권고면 사유를 보여 주고, 고쳐서 다시 올리면 공개된 글로 간다', async () => {
  serve((m, p, body) => {
    if (p === '/boards') return [200, [{ code: 'FREE', name: '자유', allow_poll: false }]];
    if (p === '/posts' && m === 'POST')
      return [422, { code: 'MODERATION_SUGGEST_EDIT', message: 'x', moderation_id: 7, reason_codes: ['PERSONAL_INFO'], content_id: 31 }];
    if (p === '/posts/31' && m === 'PATCH') return [202, { id: 31, board: 'FREE', title: body.title, status: 'PUBLISHED', version: 2, created_at: '', moderation: null }];
    if (p === '/posts/31') return [200, { id: 31, board: 'FREE', title: '제목', body: '본문', author_label: '작성자', is_mine: true, like_count: 0, comment_count: 0, bookmark_count: 0, view_count: 1, liked: false, bookmarked: false, has_poll: false, created_at: new Date().toISOString(), status: 'PUBLISHED', edited: true, poll: null, comments: [] }];
    return [200, []];
  });
  const { PostDetail } = require('../src/screens/board/PostDetail');
  const tree = await render(
    <Stack initial={{ name: 'PostWrite', params: {} }}
      screens={{ PostWrite: ({ params }) => <PostWrite params={params} />, PostDetail: ({ params }) => <PostDetail params={params} /> }} />,
  );
  await act(async () => {
    tree.root.findByProps({ testID: 'title' }).props.onChangeText('제목');
    tree.root.findByProps({ testID: 'body' }).props.onChangeText('연락 주세요 010-0000-0000');
  });
  await press(tree, 'submit');
  expect(texts(tree)).toContain('표현을 다듬으면 올릴 수 있어요 (연락처·개인정보)');
  await act(async () => tree.root.findByProps({ testID: 'body' }).props.onChangeText('연락은 앱에서'));
  await press(tree, 'retry');
  expect(texts(tree)).toContain('작성자');
  expect(texts(tree)).toContain('본문');
});

test('게시판 목록에는 작성자 정보가 없다', async () => {
  serve((m, p) => {
    if (p === '/boards') return [200, [{ code: 'FREE', name: '자유', allow_poll: false }]];
    if (p.startsWith('/posts')) return [200, [{ id: 1, board: 'FREE', title: '점심 뭐 먹지', author_label: '작성자', is_mine: false, like_count: 2, comment_count: 1, bookmark_count: 0, view_count: 5, liked: false, bookmarked: false, has_poll: false, created_at: new Date().toISOString() }]];
    return [200, { items: [], next_cursor: null, participation_required: true, relax: [] }];
  });
  const tree = await render(<App />);
  await press(tree, 'tab-board');
  const t = texts(tree);
  expect(t).toContain('점심 뭐 먹지');
  expect(t).toContain('공감 2 · 댓글 1 · 조회 5');
});
