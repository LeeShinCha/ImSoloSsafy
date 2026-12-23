/**
 * 동의·안전 지키기: 고지문이 바뀌거나 한 번 쓴 체크가 풀리는지, 안전 확인에 막히면 받아 둔 요약·코칭이 사라지는지
 * @format
 */
import { StrictMode } from 'react';
import { Text } from 'react-native';
import ReactTestRenderer, { act } from 'react-test-renderer';

import { tokens } from '../../src/api/tokens';
import * as Nav from '../../src/community/Stack';
import { CaseCoaching } from '../../src/screens/cases/CaseCoaching';
import { CaseDualWrite } from '../../src/screens/cases/CaseDualWrite';
import { CasePublish } from '../../src/screens/cases/CasePublish';
import { CaseQuestions } from '../../src/screens/cases/CaseQuestions';
import { CaseResult } from '../../src/screens/cases/CaseResult';
import { CaseWrite } from '../../src/screens/cases/CaseWrite';

jest.mock('react-native-safe-area-context', () => require('react-native-safe-area-context/jest/mock').default);

type Tree = ReactTestRenderer.ReactTestRenderer;
type Reply = [number, unknown];
const calls: { key: string; body: any }[] = [];
const count = (key: string) => calls.filter(c => c.key === key).length;
type Routes = Record<string, Reply | ((body: any) => Reply | Promise<Reply>)>;
/** 없는 경로는 빈 200. 함수면 부를 때마다 새로 만든다. */
function serve(routes: Routes) {
  calls.length = 0;
  globalThis.fetch = jest.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const req = input instanceof Request ? input : new Request(String(input), init);
    const key = `${req.method} ${new URL(req.url).pathname.replace('/api/v1', '')}`;
    const text = req.method === 'GET' ? '' : await req.text();
    const body = text ? JSON.parse(text) : undefined;
    calls.push({ key, body });
    const route = routes[key] ?? [200, {}];
    const [status, out] = typeof route === 'function' ? await route(body) : route;
    return new Response(status === 204 ? null : JSON.stringify(out), { status, headers: { 'Content-Type': 'application/json' } });
  }) as jest.Mock;
  return routes;
}

const mounted: Tree[] = [];
beforeEach(async () => { await tokens.set({ access: 'dev', refresh: '' }); });
afterEach(async () => {
  await act(async () => { mounted.splice(0).forEach(t => t.unmount()); });
  jest.useRealTimers();
  jest.restoreAllMocks();
});
const settle = () => act(async () => {});
async function render(el: React.ReactElement) {
  let tree: Tree;
  await act(async () => { tree = ReactTestRenderer.create(el); });
  await settle();
  mounted.push(tree!);
  return tree!;
}
const has = (tree: Tree, testID: string) => tree.root.findAllByProps({ testID }).length > 0;
const prop = (tree: Tree, testID: string, name: string) => tree.root.findAll(n => n.props.testID === testID && name in n.props)[0].props[name];
const press = async (tree: Tree, testID: string) => {
  await act(async () => { prop(tree, testID, 'onPress')(); });
  await settle();
};
const change = (tree: Tree, testID: string, v: string) => act(async () => { prop(tree, testID, 'onChangeText')(v); });
/** 그려진 글이나 입력칸의 값에 text 가 있는지 */
const shows = (tree: Tree, text: string) => JSON.stringify(tree.toJSON()).includes(text);

const NOTICE = {
  title: '동의', purpose: '목적', items: ['항목'], masking: '가림', recipient: '받는 곳', country: '해당 없음', transfer_time_method: '해당 없음',
  period: '기간', retention: '보관', refusal: '거부', withdrawal: '철회',
};
const consent = (kind: string, version: string, agreed = false) => ({ kind, current_version: version, notice: NOTICE, agreed, agreed_version: agreed ? version : null, agreed_at: agreed ? '2026-12-23T00:00:00Z' : null });

// ---------------------------------------------------------------- 동의 체크
const writeEvent = (tree: Tree) => change(tree, 'f-event', '있었던 일');
const DRAFT = { id: 9, case_id: 1, status: 'DRAFT', summary: '비밀 요약이에요', content_version: 2 };
describe.each([
  { name: '사연 쓰기', el: <CaseWrite />, kind: 'CASE_AI_PROCESSING', check: 'consent-ai-check', send: 'case-submit', api: 'POST /cases', mine: undefined,
    fill: async (tree: Tree) => { await change(tree, 'f-title', '제목'); await writeEvent(tree); } },
  { name: '둘이 쓰기', el: <CaseDualWrite params={{ caseId: 1 }} />, kind: 'CASE_AI_PROCESSING', check: 'consent-ai-check', send: 'dw-submit', api: 'POST /cases/1/statement', mine: undefined,
    fill: writeEvent },
  { name: '공개 신청', el: <CasePublish params={{ caseId: 1 }} />, kind: 'CASE_PUBLIC', check: 'consent-public-check', send: 'publish-start', api: 'POST /cases/1/publish', mine: undefined,
    fill: async () => {} },
  { name: '공개 제출', el: <CasePublish params={{ caseId: 1 }} />, kind: 'CASE_PUBLIC', check: 'consent-public-check', send: 'summary-submit', api: 'POST /public-cases/9/submit', mine: DRAFT,
    fill: async () => {} },
])('이전 체크를 다시 쓰지 않는다: $name', ({ el, kind, check, send, api, mine, fill }) => {
  const base = (state: () => unknown): Routes => ({
    'GET /cases/consents': () => [200, [state()]],
    'GET /cases/1/dual': [200, { state: 'CONFIRMED', me: { can_submit: true } }],
    'GET /cases/1/public': mine ? [200, mine] : [404, { code: 'CONTENT_NOT_FOUND', message: 'x' }],
  });
  /** 화면을 열어 채우고, 고지문에 체크해서 보낸다 */
  const checkAndSend = async () => {
    const tree = await render(<Nav.Stack initial={{ name: 'S' }} screens={{ S: () => el }} />);
    await fill(tree);
    await press(tree, check);
    expect(prop(tree, send, 'disabled')).toBe(false);
    await press(tree, send);
    return tree;
  };
  /** 체크가 풀려 있고, 막힌 버튼을 억지로 눌러도 동의를 기록하지 않는다 */
  const expectUnchecked = async (tree: Tree) => {
    expect(prop(tree, check, 'aria-checked')).toBe(false);
    expect(prop(tree, send, 'disabled')).toBe(true);
    const before = count('POST /cases/consents');
    await press(tree, send);
    expect(count('POST /cases/consents')).toBe(before);
  };

  test.each([
    ['동의를 기록할 때', 'POST /cases/consents', 'CONSENT_VERSION_INVALID'],
    ['동의를 기록한 뒤', api, 'CONSENT_REQUIRED'],
  ])('%s 고지문이 바뀜', async (_, at, code) => {
    let version = 'v1';
    const routes = serve({
      ...base(() => consent(kind, version)),
      [at]: () => { version = 'v2'; return [at === api ? 403 : 422, { code, message: 'x' }]; },
    });
    const tree = await checkAndSend();
    expect(shows(tree, 'v2')).toBe(true);
    await expectUnchecked(tree);

    delete routes[at];
    await press(tree, check);
    await press(tree, send);
    expect(calls.filter(c => c.key === 'POST /cases/consents').map(c => c.body.version)).toEqual(['v1', 'v2']);
  });

  test('동의를 기록한 뒤 다른 기기에서 철회함 (고지문은 그대로)', async () => {
    let agreed = false;
    const routes = serve({
      ...base(() => consent(kind, 'v1', agreed)),
      'POST /cases/consents': () => { agreed = true; return [200, consent(kind, 'v1', true)]; },
      [api]: () => { agreed = false; return [403, { code: 'CONSENT_REQUIRED', message: 'x' }]; },
    });
    const tree = await checkAndSend();
    await expectUnchecked(tree);

    delete routes[api];
    await press(tree, check);
    await press(tree, send);
    expect(count('POST /cases/consents')).toBe(2);
    expect(count(api)).toBe(2);
  });

  test('동의는 기록됐고 다음 요청만 실패하면, 그대로 다시 누를 수 있고 동의는 한 번만 기록한다', async () => {
    let agreed = false;
    serve({
      ...base(() => consent(kind, 'v1', agreed)),
      'POST /cases/consents': () => { agreed = true; return [200, consent(kind, 'v1', true)]; },
      [api]: [500, { code: 'INTERNAL', message: 'x' }],
    });
    const tree = await checkAndSend();
    expect(prop(tree, send, 'disabled')).toBe(false);
    await press(tree, send);
    expect(count(api)).toBe(2);
    expect(count('POST /cases/consents')).toBe(1);
  });
});

test('공개 신청: 요약을 만들 때 쓴 체크로, 철회한 뒤의 제출에서 동의를 다시 기록하지 않는다', async () => {
  let agreed = false;
  serve({
    'GET /cases/consents': () => [200, [consent('CASE_PUBLIC', 'v1', agreed)]],
    'GET /cases/1/public': [404, { code: 'CONTENT_NOT_FOUND', message: 'x' }],
    'POST /cases/consents': () => { agreed = true; return [200, consent('CASE_PUBLIC', 'v1', true)]; },
    'POST /cases/1/publish': [200, DRAFT],
    'POST /public-cases/9/submit': () => { agreed = false; return [403, { code: 'CONSENT_REQUIRED', message: 'x' }]; },
  });
  const tree = await render(<Nav.Stack initial={{ name: 'S' }} screens={{ S: () => <CasePublish params={{ caseId: 1 }} /> }} />);
  await press(tree, 'consent-public-check');
  await press(tree, 'publish-start');
  await press(tree, 'summary-submit');
  expect(prop(tree, 'consent-public-check', 'aria-checked')).toBe(false);
  expect(prop(tree, 'summary-submit', 'disabled')).toBe(true);
  await press(tree, 'summary-submit');
  expect(count('POST /cases/consents')).toBe(1);
  expect(count('POST /public-cases/9/submit')).toBe(1);
});

// ---------------------------------------------------------------- 보내는 중에 화면을 닫음
const failure = (status: number, code: string): Reply => [status, { code, message: 'x' }];
describe.each([
  { name: '사연 쓰기', el: <CaseWrite />, send: 'case-submit', api: 'POST /cases', saved: [201, { id: 5, status: 'RECEIVED' }] as Reply,
    fill: async (tree: Tree) => { await change(tree, 'f-title', '제목'); await writeEvent(tree); },
    errors: [failure(403, 'CONSENT_REQUIRED'), failure(402, 'PLUS_REQUIRED'), failure(500, 'INTERNAL')] },
  { name: '둘이 쓰기', el: <CaseDualWrite params={{ caseId: 1 }} />, send: 'dw-submit', api: 'POST /cases/1/statement', saved: [200, {}] as Reply,
    fill: writeEvent,
    errors: [failure(403, 'CONSENT_REQUIRED'), failure(409, 'DUAL_ENDED'), failure(500, 'INTERNAL')] },
])('보내는 중에 화면을 닫음: $name', ({ el, send, api, saved, fill, errors }) => {
  const Home = () => {
    const nav = Nav.useNav();
    return <Text testID="home" onPress={() => nav.push('S')}>목록</Text>;
  };
  const Moved = () => <Text testID="moved">옮겨 감</Text>;
  /** 목록에서 들어와 보내고, at 의 답을 기다리는 중이다. late(답) 을 부르면 그 답이 도착하고, 그 뒤에 나간 요청들을 준다. */
  const sending = async (at: string, agreed: boolean) => {
    let answer = (_: Reply) => {};
    serve({
      'GET /cases/consents': [200, [consent('CASE_AI_PROCESSING', 'v1', agreed)]],
      'GET /cases/1/dual': [200, { state: 'CONFIRMED', me: { can_submit: true } }],
      [at]: () => new Promise<Reply>(done => { answer = done; }),
    });
    const screens = { Home: () => <Home />, S: () => el, CaseQuestions: Moved, CaseDualStatus: Moved };
    const tree = await render(<StrictMode><Nav.Stack initial={{ name: 'Home' }} screens={screens} /></StrictMode>);
    await press(tree, 'home');
    await fill(tree);
    if (!agreed) await press(tree, 'consent-ai-check');
    await press(tree, send);
    expect(count(at)).toBe(1);
    const late = async (reply: Reply) => {
      const before = calls.length;
      await act(async () => { answer(reply); await new Promise<void>(done => { setTimeout(done, 20); }); });
      return calls.slice(before).map(c => c.key);
    };
    return { tree, late };
  };

  test('동의를 기록하는 사이 로그아웃하고 다른 회원이 들어오면, 쓴 글을 보내지 않는다', async () => {
    const { late } = await sending('POST /cases/consents', false);
    await act(async () => { mounted.splice(0).forEach(t => t.unmount()); });
    await tokens.set({ access: 'other', refresh: '' });
    expect(await late([200, consent('CASE_AI_PROCESSING', 'v1', true)])).not.toContain(api);
    expect(count(api)).toBe(0);
  });

  test('성공 응답이 늦게 와도 지금 화면을 바꾸지 않는다. 닫지 않았으면 다음 화면으로 간다', async () => {
    const left = await sending(api, true);
    await press(left.tree, 'nav-back');
    await left.late(saved);
    expect([has(left.tree, 'home'), has(left.tree, 'moved')]).toEqual([true, false]);

    const stayed = await sending(api, true);
    await stayed.late(saved);
    expect(has(stayed.tree, 'moved')).toBe(true);
  });

  test('오류 응답이 늦게 와도 새 요청을 보내지 않는다', async () => {
    for (const error of errors) {
      const { tree, late } = await sending(api, true);
      await press(tree, 'nav-back');
      expect(await late(error)).toEqual([]);
      expect(has(tree, 'home')).toBe(true);
    }
  });
});

// ---------------------------------------------------------------- 안전 확인에 막힘
const coaching = (word: string, status = 'READY') => ({
  case_status: 'COMPLETED', coaching_status: { status }, note: `${word} 안내`,
  plans: [{ id: 3, case_id: 1, behavior: 'B', label: `${word} 과제`, status: 'ACTIVE', note: `${word} 코칭`, steps: [{ idx: 0, text: `${word} 걸음`, done: false }] }],
});
const BLOCKED: [string, object, string][] = [
  ['SAFETY_UNCERTAIN', {}, 'CaseQuestions'],
  ['SAFETY_CHECK_ERROR', {}, 'CaseQuestions'],
  ['CASE_NOT_READY', { safety_check: 'RUNNING' }, 'CaseQuestions'],
  ['CASE_SAFETY_LOCKED', {}, 'CaseSafety'],
];
/** 화면을 바꾸지 않는 가짜 이동: 옮겨 가기 전에 글을 비웠는지까지 본다 */
function stubNav() {
  const replace = jest.fn();
  jest.spyOn(Nav, 'useNav').mockReturnValue({ push: jest.fn(), pop: jest.fn(), replace, depth: 1 });
  return replace;
}

describe.each(BLOCKED)('안전 확인에 막히면(%s) 받아 둔 글을 비우고 안내로 보낸다', (code, extra, screen) => {
  const blocked: Reply = [409, { code, message: 'x', ...extra }];

  test.each([
    ['다시 열 때', 'DRAFT', 'GET /cases/1/public', null],
    ['저장', 'DRAFT', 'PATCH /public-cases/9', 'summary-save'],
    ['제출', 'DRAFT', 'POST /public-cases/9/submit', 'summary-submit'],
    ['이 사연만 내리기', 'PENDING', 'POST /public-cases/9/withdraw', 'publish-withdraw'],
    ['공개 동의 철회 뒤 다시 읽기', 'PUBLISHED', 'GET /cases/1/public', 'consent-public-withdraw'],
    ['요약 다시 만들기', 'REJECTED', 'POST /cases/1/publish', 'publish-again'],
  ])('공개 신청 · %s', async (_, status, at, button) => {
    const replace = stubNav();
    const routes = serve({
      'GET /cases/consents': [200, [consent('CASE_PUBLIC', 'v1', true)]],
      'DELETE /cases/consents/CASE_PUBLIC': [204, null],
      'GET /cases/1/public': [200, { ...DRAFT, status }],
    });
    if (!button) routes[at] = blocked;
    const tree = await render(<CasePublish params={{ caseId: 1 }} />);
    if (button) {
      expect(shows(tree, '비밀 요약이에요')).toBe(true);
      if (button === 'summary-save') await change(tree, 'summary-input', '비밀 요약이에요. 고쳤어요');
      routes[at] = blocked;
      await press(tree, button);
    }
    expect(shows(tree, '비밀 요약')).toBe(false);
    expect(replace.mock.calls).toEqual([[screen, { caseId: 1 }]]);
  });

  test.each([
    ['처음 열 때', 'GET /cases/1/coaching'],
    ['새로고침', 'GET /cases/1/coaching'],
    ['기다리는 동안 다시 묻기', 'GET /cases/1/coaching'],
    ['체크', 'POST /coaching/3/checks/0'],
  ])('코칭 · %s', async (how, at) => {
    jest.useFakeTimers();
    const replace = stubNav();
    const routes = serve({
      'GET /cases/1/coaching': [200, coaching('비밀', 'PENDING')],
    });
    if (how === '처음 열 때') routes[at] = blocked;
    const tree = await render(<CaseCoaching params={{ caseId: 1 }} />);
    if (how !== '처음 열 때') {
      expect(shows(tree, '비밀 코칭')).toBe(true);
      routes[at] = blocked;
      if (how === '새로고침') await press(tree, 'coaching-reload');
      else if (how === '체크') await press(tree, 'check-3-0');
      else await act(async () => { await jest.advanceTimersByTimeAsync(2100); });
    }
    expect(shows(tree, '비밀')).toBe(false);
    expect(replace.mock.calls).toEqual([[screen, { caseId: 1 }]]);
    await act(async () => { await jest.advanceTimersByTimeAsync(60000); });
    expect(replace).toHaveBeenCalledTimes(1); // 비운 뒤에는 더 묻지도, 또 옮기지도 않는다
  });
});

// 안전 전환 때 서버가 과제를 지우므로, 열어 둔 화면의 체크에는 409 가 아니라 404 가 온다
const GONE: Reply = [404, { code: 'CONTENT_NOT_FOUND', message: 'x' }];
test.each<[string, Reply, unknown[]]>([
  ['안전 전환됨', [409, { code: 'CASE_SAFETY_LOCKED', message: 'x' }], [['CaseSafety', { caseId: 1 }]]],
  ['새 코칭이 있음', [200, coaching('새로운')], []],
  ['사연도 없음', GONE, []],
])('코칭 체크가 404 면 바로 비우고 한 번만 다시 읽는다: %s', async (how, again, moved) => {
  jest.useFakeTimers();
  const replace = stubNav();
  const routes = serve({ 'GET /cases/1/coaching': [200, coaching('비밀')], 'POST /coaching/3/checks/0': GONE });
  const tree = await render(<CaseCoaching params={{ caseId: 1 }} />);
  let answer = (_: Reply) => {};
  routes['GET /cases/1/coaching'] = () => new Promise<Reply>(done => { answer = done; });
  await press(tree, 'check-3-0');
  expect(shows(tree, '비밀')).toBe(false); // 다시 읽은 답이 오기 전에 이미 비어 있다
  await act(async () => { answer(again); });
  await act(async () => { await jest.advanceTimersByTimeAsync(60000); });
  expect(shows(tree, '비밀')).toBe(false);
  expect(shows(tree, '새로운 코칭')).toBe(how === '새 코칭이 있음');
  expect(replace.mock.calls).toEqual(moved);
  expect(count('GET /cases/1/coaching')).toBe(2);
});

const SCREENS: Nav.ScreenMap = {
  CasePublish: ({ params }) => <CasePublish params={params} />,
  CaseCoaching: ({ params }) => <CaseCoaching params={params} />,
  CaseQuestions: ({ params }) => <CaseQuestions params={params} />,
  CaseResult: ({ params }) => <CaseResult params={params} />,
};

test.each([
  ['CasePublish', '못 마침'], ['CaseCoaching', '못 마침'], ['CasePublish', '재검사 중'], ['CaseCoaching', '재검사 중'],
])('안내 화면으로 간 뒤에는 오가지 않는다: %s, 안전 확인 %s', async (from, state) => {
  jest.useFakeTimers();
  const failed = state === '못 마침';
  const block: Reply = [409, failed ? { code: 'SAFETY_UNCERTAIN', message: 'x' } : { code: 'CASE_NOT_READY', message: 'x', safety_check: 'RUNNING' }];
  serve({
    'GET /cases/consents': [200, [consent('CASE_PUBLIC', 'v1', true)]],
    'GET /cases/1/public': block, 'GET /cases/1/coaching': block, 'GET /cases/1/result': block,
    'GET /cases/1/questions': [200, {
      status: 'COMPLETED', turns: [], pending_seq: null, can_skip: false, disclaimer: 'd',
      ...(failed ? { failure: { code: 'SAFETY_UNCERTAIN', step: 'SAFETY', message: '확인을 못 마쳤어요' } } : { safety_check: 'RUNNING' }),
    }],
  });
  const tree = await render(<Nav.Stack initial={{ name: from, params: { caseId: 1 } }} screens={SCREENS} />);
  await act(async () => { await jest.advanceTimersByTimeAsync(60000); });
  expect(has(tree, failed ? 'uncertain-message' : 'q-status')).toBe(true);
  expect(count('GET /cases/1/public') + count('GET /cases/1/coaching')).toBe(1);
  expect(count('GET /cases/1/result')).toBe(0);
});

test('화면을 떠난 뒤 늦게 온 안전 오류는 지금 화면을 바꾸지 않는다', async () => {
  let answer = (_: Reply) => {};
  serve({ 'GET /cases/1/coaching': () => new Promise<Reply>(done => { answer = done; }) });
  const Home = () => {
    const nav = Nav.useNav();
    return <Text testID="home" onPress={() => nav.push('CaseCoaching', { caseId: 1 })}>목록</Text>;
  };
  const tree = await render(<Nav.Stack initial={{ name: 'Home' }} screens={{ ...SCREENS, Home: () => <Home /> }} />);
  await press(tree, 'home');
  await press(tree, 'nav-back');
  await act(async () => { answer([409, { code: 'SAFETY_UNCERTAIN', message: 'x' }]); });
  await settle();
  expect(has(tree, 'home')).toBe(true);
});
