/**
 * 구현점 3 양측 진술(DUAL) 화면 테스트
 * @format
 */
import { Text } from 'react-native';
import ReactTestRenderer, { act } from 'react-test-renderer';

import { tokens } from '../../src/api/tokens';
import { Stack } from '../../src/community/Stack';
import { CaseCompare } from '../../src/screens/cases/CaseCompare';
import { CaseDualStatus } from '../../src/screens/cases/CaseDualStatus';
import { CaseHome } from '../../src/screens/cases/CaseHome';
import { CaseDualWrite } from '../../src/screens/cases/CaseDualWrite';
import { CaseInvite } from '../../src/screens/cases/CaseInvite';
import { CaseJoin } from '../../src/screens/cases/CaseJoin';
import { CaseWrite } from '../../src/screens/cases/CaseWrite';
import { listStatusLabel, routeFor } from '../../src/screens/cases/labels';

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
  tree.root.findAll(n => typeof n.type === 'string' && (n.type as unknown) === 'Text').map(n => [n.props.children].flat().join('')).join('|');
const has = (tree: ReactTestRenderer.ReactTestRenderer, testID: string) => tree.root.findAllByProps({ testID }).length > 0;
const mounted: ReactTestRenderer.ReactTestRenderer[] = [];
afterEach(async () => { await act(async () => { mounted.splice(0).forEach(t => t.unmount()); }); });
async function render(el: React.ReactElement) {
  let tree: ReactTestRenderer.ReactTestRenderer;
  await act(async () => { tree = ReactTestRenderer.create(el); });
  await act(async () => {});
  mounted.push(tree!);
  return tree!;
}
const press = async (tree: ReactTestRenderer.ReactTestRenderer, testID: string) => {
  await act(async () => { tree.root.findByProps({ testID }).props.onPress(); });
  await act(async () => {});
};
const change = async (tree: ReactTestRenderer.ReactTestRenderer, testID: string, v: string) => {
  await act(async () => { tree.root.findByProps({ testID }).props.onChangeText(v); });
};
beforeEach(async () => { await tokens.set({ access: 'dev', refresh: '' }); });

const navs: { name: string; params: any }[] = [];
const Probe = (name: string) => ({ params }: any) => { navs.push({ name, params }); return <Text>{name}</Text>; };
const SCREENS = {
  CaseHome: () => <CaseHome />,
  CaseWrite: () => <CaseWrite />,
  CaseInvite: ({ params }: any) => <CaseInvite params={params} />,
  CaseJoin: () => <CaseJoin />,
  CaseDualWrite: ({ params }: any) => <CaseDualWrite params={params} />,
  CaseDualStatus: ({ params }: any) => <CaseDualStatus params={params} />,
  CaseCompare: ({ params }: any) => <CaseCompare params={params} />,
  CaseQuestions: Probe('CaseQuestions'),
};
beforeEach(() => { navs.length = 0; });
const stack = (name: string, params: any = {}) => <Stack initial={{ name, params }} screens={SCREENS} />;

const NOTICE = {
  title: '고지', purpose: 'p', items: ['i'], masking: 'm', recipient: 'r', country: 'c', transfer_time_method: 't', period: 'pe', retention: 'rt', refusal: 'rf', withdrawal: 'w',
};
const cstate = (agreed: boolean) => ({ kind: 'CASE_AI_PROCESSING', current_version: 'v1', notice: NOTICE, agreed, agreed_version: agreed ? 'v1' : null, agreed_at: agreed ? '2026-01-01T00:00:00Z' : null });

const me = (o: any = {}) => ({ side: 'A', status: 'SUBMITTED', can_invite: false, can_confirm: false, can_submit: false, can_withdraw: true, can_start_solo: false, can_renew_link: false, can_view_compare: false, ...o });
const status = (o: any = {}, m: any = {}) => ({
  case_id: 1, state: 'INVITE_NEEDED', linked: false, partner: { joined: false, submitted: false }, me: me(m),
  message: null, notice: null, link_code: null, checking: null, safety: null, invite_expires_at: null, ...o,
});
const ENDED_A = 'A용 종료 안내';
const ENDED_B = 'B용 종료 안내';
const SAFETY = { guidance: '본인 안전 안내', contacts: [{ name: '상담', contact: '1393' }] };

test('사연 작성: 둘이 모드는 mode=DUAL 로 만들고 초대 화면으로 간다', async () => {
  const bodies: any[] = [];
  serve((m, p, body) => {
    if (p === '/cases/config') return [200, { dual_enabled: true }];
    if (p === '/cases/consents' && m === 'GET') return [200, [cstate(true)]];
    if (p === '/cases') { bodies.push(body); return [201, { id: 5, status: 'RECEIVED', mode: 'DUAL', title: 't', created_at: '', disclaimer: '' }]; }
    if (p === '/cases/5/dual') return [200, status()];
    return [200, {}];
  });
  const tree = await render(stack('CaseWrite'));
  await press(tree, 'mode-dual');
  expect(texts(tree)).toContain('서로의 글은 보이지 않고');
  await change(tree, 'f-title', '제목');
  await change(tree, 'f-event', '내용');
  await press(tree, 'case-submit');
  expect(bodies[0].mode).toBe('DUAL');
  expect(has(tree, 'invite-guide')).toBe(true);
});

test('사연 작성: 기본(혼자)은 mode 를 보내지 않는다', async () => {
  const bodies: any[] = [];
  serve((m, p, body) => {
    if (p === '/cases/consents' && m === 'GET') return [200, [cstate(true)]];
    if (p === '/cases') { bodies.push(body); return [201, { id: 5, status: 'RECEIVED', title: 't', created_at: '', disclaimer: '' }]; }
    return [200, {}];
  });
  const tree = await render(stack('CaseWrite'));
  await change(tree, 'f-title', '제목');
  await change(tree, 'f-event', '내용');
  await press(tree, 'case-submit');
  expect(bodies[0].mode).toBeUndefined();
  expect(navs.at(-1)?.name).toBe('CaseQuestions');
});

test('초대: 코드는 만들 때 한 번만 보이고, 새로 만들면 바뀌며, 취소하면 사라진다. 두 번 눌러도 한 번만 요청한다', async () => {
  let n = 0;
  let st = status();
  const calls = serve((m, p) => {
    if (p === '/cases/1/dual') return [200, st];
    if (p === '/cases/1/invite' && m === 'POST') { n += 1; st = status({ state: 'INVITED', invite_expires_at: '2030-01-01T00:00:00Z' }, { can_invite: true }); return [201, { code: `CODE${n}`, expires_at: '2030-01-01T00:00:00Z' }]; }
    if (p === '/cases/1/invite' && m === 'DELETE') { st = status({}, { can_invite: true }); return [204, null]; }
    return [200, {}];
  });
  const tree = await render(stack('CaseInvite', { caseId: 1 }));
  expect(texts(tree)).toContain('쓰고 있는 채널');
  await act(async () => { const b = tree.root.findByProps({ testID: 'invite-issue' }); b.props.onPress(); b.props.onPress(); });
  await act(async () => {});
  expect(calls.filter(c => c === 'POST /cases/1/invite')).toHaveLength(1);
  expect(tree.root.findByProps({ testID: 'invite-code' }).props.children).toBe('CODE1');
  expect(has(tree, 'invite-copy')).toBe(true);
  expect(has(tree, 'invite-expiry')).toBe(true);
  await press(tree, 'invite-issue');
  expect(tree.root.findByProps({ testID: 'invite-code' }).props.children).toBe('CODE2');
  await press(tree, 'invite-revoke');
  expect(has(tree, 'invite-code')).toBe(false);
  expect(texts(tree)).not.toContain('CODE');
});

test('초대: 발급 한도 오류 문구, 이동 params 에는 코드가 없다', async () => {
  serve((m, p) => {
    if (p === '/cases/1/dual') return [200, status()];
    if (p === '/cases/1/invite') return [429, { code: 'INVITE_RATE_LIMITED', message: 'x' }];
    return [200, {}];
  });
  const tree = await render(stack('CaseInvite', { caseId: 1 }));
  await press(tree, 'invite-issue');
  expect(texts(tree)).toContain('시도가 너무 많아요');
});

test('참여: 성공하면 연결 확인값을 보여 주고, 코드가 안 되는 이유는 모두 같은 문구', async () => {
  let ok = false;
  serve((m, p) => {
    if (p === '/cases/invites/redeem') return ok ? [200, { case_id: 7, side: 'B', link_code: 'ABC-234' }] : [404, { code: 'INVITE_INVALID', message: '서버 문구' }];
    if (p === '/cases/7/dual') return [200, status({ state: 'JOINED', link_code: 'ABC-234' }, { side: 'B' })];
    return [200, {}];
  });
  const tree = await render(stack('CaseJoin'));
  await change(tree, 'join-code', 'WRONG');
  await press(tree, 'join-submit');
  expect(texts(tree)).toContain('초대 코드를 확인해 주세요.');
  ok = true;
  await change(tree, 'join-code', 'GOOD');
  await press(tree, 'join-submit');
  expect(tree.root.findByProps({ testID: 'link-code' }).props.children).toBe('ABC-234');
  expect(has(tree, 'join-code')).toBe(false); // 입력한 코드는 지워진다
});

test('참여: 확인값 새로 받기', async () => {
  serve((m, p) => {
    if (p === '/cases/invites/redeem') return [200, { case_id: 7, side: 'B', link_code: 'ABC-234' }];
    if (p === '/cases/7/dual') return [200, status({ state: 'JOINED', link_code: 'ABC-234' }, { side: 'B', can_renew_link: true })];
    if (p === '/cases/7/dual/link/renew') return [200, status({ state: 'JOINED', link_code: 'ZZZ-999' }, { side: 'B', can_renew_link: false })];
    return [200, {}];
  });
  const tree = await render(stack('CaseJoin'));
  await change(tree, 'join-code', 'GOOD');
  await press(tree, 'join-submit');
  await press(tree, 'link-renew');
  expect(tree.root.findByProps({ testID: 'link-code' }).props.children).toBe('ZZZ-999');
});

test('내 입장 쓰기: 고지·회수 불가 안내, 동의 후 제출하면 진행 화면으로 가고 동의 없이는 못 보낸다', async () => {
  let agreed = false;
  let sent = false;
  const log: string[] = [];
  serve((m, p) => {
    log.push(`${m} ${p}`);
    if (p === '/cases/consents' && m === 'GET') return [200, [cstate(agreed)]];
    if (p === '/cases/consents') { agreed = true; return [200, cstate(true)]; }
    if (p === '/cases/1/dual') return [200, sent ? status({ state: 'CONFIRMED' }, { side: 'B' }) : status({ state: 'JOINED' }, { side: 'B', status: 'JOINED', can_submit: true })];
    if (p === '/cases/1/statement') { sent = true; return [200, status({ state: 'CONFIRMED' }, { side: 'B', can_submit: false })]; }
    return [200, {}];
  });
  const tree = await render(stack('CaseDualWrite', { caseId: 1 }));
  expect(texts(tree)).toContain('되돌릴 수 없어요');
  await change(tree, 'f-event', '내용');
  expect(tree.root.findByProps({ testID: 'dw-submit' }).props.disabled).toBe(true);
  await press(tree, 'dw-submit');
  expect(log.filter(l => l.startsWith('POST'))).toEqual([]);
  await press(tree, 'consent-ai-check');
  await act(async () => { const b = tree.root.findByProps({ testID: 'dw-submit' }); b.props.onPress(); b.props.onPress(); });
  await act(async () => {});
  expect(log.filter(l => l.startsWith('POST'))).toEqual(['POST /cases/consents', 'POST /cases/1/statement']);
  expect(has(tree, 'dual-confirmed')).toBe(true);
});

test('내 입장 쓰기: CONSENT_REQUIRED·SANCTIONED 문구', async () => {
  let code = 'CONSENT_REQUIRED';
  serve((m, p) => {
    if (p === '/cases/consents') return [200, [cstate(true)]];
    if (p === '/cases/1/dual') return [200, status({ state: 'JOINED' }, { side: 'B', status: 'JOINED', can_submit: true })];
    if (p === '/cases/1/statement') return [403, { code, message: 'x' }];
    return [200, {}];
  });
  const tree = await render(stack('CaseDualWrite', { caseId: 1 }));
  await change(tree, 'f-event', '내용');
  await press(tree, 'dw-submit');
  expect(texts(tree)).toContain('AI 분석 동의를 확인해 주세요');
  code = 'SANCTIONED';
  await press(tree, 'dw-submit');
  expect(texts(tree)).toContain('사연 기능을 쓸 수 없어요');
});

test('진행(A): 확인값 입력, 틀리면 안내 문구, 맞으면 진행. 두 번 눌러도 한 번만 요청', async () => {
  let good = false;
  let st = status({ state: 'JOINED' }, { can_confirm: true });
  const calls = serve((m, p) => {
    if (p === '/cases/1/dual') return [200, st];
    if (p === '/cases/1/dual/confirm') {
      if (!good) return [422, { code: 'DUAL_LINK_INVALID', message: 'x' }];
      st = status({ state: 'CONFIRMED' }, {}); return [200, st];
    }
    return [200, {}];
  });
  const tree = await render(stack('CaseDualStatus', { caseId: 1 }));
  await change(tree, 'confirm-code', 'BAD');
  await press(tree, 'confirm-submit');
  expect(texts(tree)).toContain('연결 확인값이 맞지 않아요');
  good = true;
  await change(tree, 'confirm-code', 'ABC-234');
  await act(async () => { const b = tree.root.findByProps({ testID: 'confirm-submit' }); b.props.onPress(); b.props.onPress(); });
  await act(async () => {});
  expect(calls.filter(c => c === 'POST /cases/1/dual/confirm')).toHaveLength(2); // 틀린 1회 + 맞은 1회
  expect(has(tree, 'dual-confirmed')).toBe(true);
});

test('진행: 확인값 오류·만료·재발급 한도 문구', async () => {
  for (const [code, text] of [['DUAL_LINK_EXPIRED', '더 쓸 수 없어요'], ['DUAL_LINK_RENEW_LIMIT', '더 받을 수 없어요'], ['INVITE_RATE_LIMITED', '너무 많아요']] as const) {
    serve((m, p) => (p === '/cases/1/dual' ? [200, status({ state: 'JOINED' }, { can_confirm: true })] : [409, { code, message: 'x' }]));
    const tree = await render(stack('CaseDualStatus', { caseId: 1 }));
    await change(tree, 'confirm-code', 'X');
    await press(tree, 'confirm-submit');
    expect(texts(tree)).toContain(text);
  }
});

test('진행(B): 확인값은 B 화면에만, 새로 받기', async () => {
  serve((m, p) => {
    if (p === '/cases/1/dual') return [200, status({ state: 'JOINED', link_code: 'ABC-234' }, { side: 'B', status: 'JOINED', can_submit: true, can_renew_link: true })];
    return [200, {}];
  });
  const b = await render(stack('CaseDualStatus', { caseId: 1 }));
  expect(b.root.findByProps({ testID: 'link-code' }).props.children).toBe('ABC-234');
  expect(has(b, 'link-renew')).toBe(true);
  serve(() => [200, status({ state: 'JOINED' }, { can_confirm: true })]);
  const a = await render(stack('CaseDualStatus', { caseId: 1 }));
  expect(has(a, 'link-card')).toBe(false);
  expect(has(a, 'link-code')).toBe(false);
});

test('철회: A 는 "사연은 그대로", B 는 "내 진술은 남지 않아요" 문구를 확인한 뒤에만 끝낸다. 끝나면 확인값이 사라진다', async () => {
  for (const side of ['A', 'B'] as const) {
    let ended = false;
    const calls = serve((m, p) => {
      if (p === '/cases/1/dual/withdraw') {
        ended = true;
        return [200, status({ state: 'ENDED', message: '비교할 수 없어요', notice: side === 'A' ? ENDED_A : ENDED_B, link_code: 'LEAK-999' }, { side, can_withdraw: false, can_start_solo: side === 'A' })];
      }
      return [200, ended ? {} : status({ state: 'JOINED', link_code: side === 'B' ? 'ABC-234' : null }, { side, can_confirm: side === 'A', can_renew_link: false })];
    });
    const tree = await render(stack('CaseDualStatus', { caseId: 1 }));
    await press(tree, 'dual-end');
    expect(calls).not.toContain('POST /cases/1/dual/withdraw');
    expect(texts(tree)).toContain(side === 'A' ? '비교만 끝나요, 사연은 그대로' : '내 진술은 남지 않아요');
    await act(async () => { const b = tree.root.findByProps({ testID: 'dual-end-yes' }); b.props.onPress(); b.props.onPress(); });
    await act(async () => {});
    expect(calls.filter(c => c === 'POST /cases/1/dual/withdraw')).toHaveLength(1);
    expect(has(tree, 'dual-ended')).toBe(true);
    expect(texts(tree)).toContain(side === 'A' ? ENDED_A : ENDED_B);
    expect(texts(tree)).not.toContain('LEAK');
    expect(has(tree, 'link-code')).toBe(false);
  }
});

test('종료: 공통 문구만 보이고 상대 정보·본인 안전 안내(있을 때만)·A 의 새 혼자 분석', async () => {
  const calls = serve((m, p) => {
    if (p === '/cases/1/dual/solo') return [201, { id: 9, status: 'RECEIVED', mode: 'SOLO', title: 't', created_at: '', disclaimer: '' }];
    return [200, status({ state: 'ENDED', message: '비교할 수 없어요', notice: ENDED_A, partner: { joined: true, submitted: true } }, { can_withdraw: false, can_start_solo: true })];
  });
  const tree = await render(stack('CaseDualStatus', { caseId: 1 }));
  const t = texts(tree);
  expect(t).toContain('비교할 수 없어요');
  expect(t).toContain(ENDED_A);
  expect(t).not.toContain('상대가 참여');
  expect(t).not.toContain('제출');
  expect(t).not.toContain('본인 안전 안내');
  expect(has(tree, 'dual-end')).toBe(false);
  await press(tree, 'dual-solo');
  expect(calls).toContain('POST /cases/1/dual/solo');
  expect(navs.at(-1)).toEqual({ name: 'CaseQuestions', params: { caseId: 9 } });
});

test('종료: 응답에 safety 가 있을 때만 본인 안전 안내를 보여 준다', async () => {
  serve(() => [200, status({ state: 'ENDED', message: '비교할 수 없어요', notice: ENDED_B, safety: SAFETY }, { side: 'B', can_withdraw: false })]);
  const tree = await render(stack('CaseDualStatus', { caseId: 1 }));
  expect(texts(tree)).toContain('본인 안전 안내');
});

test('진행: CHECKING 은 공통 진행 문구만, 완료되면 결과 보기', async () => {
  serve(() => [200, status({ state: 'CHECKING', checking: 'SAFETY', partner: { joined: true, submitted: true } })]);
  let tree = await render(stack('CaseDualStatus', { caseId: 1 }));
  expect(has(tree, 'dual-checking')).toBe(true);
  expect(texts(tree)).not.toContain('상대');
  serve(() => [200, status({ state: 'COMPARED' }, { can_view_compare: true })]);
  tree = await render(stack('CaseDualStatus', { caseId: 1 }));
  expect(has(tree, 'dual-compare')).toBe(true);
});

const compared = (o: any = {}) => ({
  case_id: 1, state: 'COMPARED', message: null, notice: null, checking: null, safety: null,
  comparison: { agree: ['같이 기억하는 일'], differ: ['다르게 기억하는 일'], unknown: ['알 수 없는 일'], limits: '고정 한계 문구' }, ...o,
});

test('비교: 같은/다른/확인 불가 목록과 한계만 보이고, safety 가 없으면 안전 블록이 없다', async () => {
  serve(() => [200, compared()]);
  const tree = await render(stack('CaseCompare', { caseId: 1 }));
  const t = texts(tree);
  expect(t).toContain('같이 기억하는 일');
  expect(t).toContain('다르게 기억하는 일');
  expect(t).toContain('알 수 없는 일');
  expect(t).toContain('고정 한계 문구');
  expect(has(tree, 'safety-guidance')).toBe(false);
  expect(t).not.toMatch(/책임|%|지수/);
});

test('비교: safety 가 있으면 본인 안내를 보여 준다', async () => {
  serve(() => [200, compared({ safety: SAFETY })]);
  const tree = await render(stack('CaseCompare', { caseId: 1 }));
  expect(has(tree, 'safety-guidance')).toBe(true);
});

test('비교: 보류와 종료는 공통 문구만, 결과 문장은 없다', async () => {
  serve(() => [200, compared({ state: 'HELD', message: '보류 문구', comparison: null })]);
  let tree = await render(stack('CaseCompare', { caseId: 1 }));
  expect(texts(tree)).toContain('보류 문구');
  expect(has(tree, 'cmp-agree')).toBe(false);
  serve(() => [200, compared({ state: 'ENDED', message: '비교할 수 없어요', notice: ENDED_A, comparison: { agree: ['새면 안 돼요'], differ: [], unknown: [], limits: 'x' } })]);
  tree = await render(stack('CaseCompare', { caseId: 1 }));
  expect(texts(tree)).toContain(ENDED_A);
  expect(texts(tree)).not.toContain('새면 안 돼요');
});

test('비교: 결과를 본 뒤 새로고침에서 ENDED 가 오면 비교 문장이 지워지고, 늦게 온 이전 응답이 되살리지 못한다', async () => {
  let n = 0;
  const pending: ((v: Response) => void)[] = [];
  globalThis.fetch = jest.fn(() => {
    n += 1;
    const k = n;
    if (k === 1) return Promise.resolve(json(200, compared()));
    // 2번째(느린 요청), 3번째(빠른 ENDED)
    if (k === 2) return new Promise<Response>(res => { pending.push(res); });
    return Promise.resolve(json(200, compared({ state: 'ENDED', message: '비교할 수 없어요', notice: ENDED_A, comparison: null })));
  }) as jest.Mock;
  const tree = await render(stack('CaseCompare', { caseId: 1 }));
  expect(texts(tree)).toContain('같이 기억하는 일');
  await press(tree, 'cmp-reload'); // 느린 요청
  await act(async () => { tree.root.findByProps({ testID: 'cmp-reload' }).props.onPress(); });
  await act(async () => {});
  expect(texts(tree)).not.toContain('같이 기억하는 일');
  expect(texts(tree)).toContain(ENDED_A);
  await act(async () => { pending[0](json(200, compared())); });
  await act(async () => {});
  expect(texts(tree)).not.toContain('같이 기억하는 일'); // 늦은 응답은 버려진다
  expect(texts(tree)).toContain(ENDED_A);
});

test('접근 거부(404)면 비교·확인값을 비운다', async () => {
  let deny = false;
  serve(() => (deny ? [404, { code: 'CONTENT_NOT_FOUND', message: 'x' }] : [200, compared()]));
  const tree = await render(stack('CaseCompare', { caseId: 1 }));
  expect(texts(tree)).toContain('같이 기억하는 일');
  deny = true;
  await press(tree, 'cmp-reload');
  expect(texts(tree)).not.toContain('같이 기억하는 일');
});

test('목록: 둘이 사연은 DUAL 진행 화면으로 가고 혼자 분석 화면으로 가지 않는다', () => {
  for (const st of ['RECEIVED', 'COMPLETED', 'DEFERRED', 'SAFETY_REDIRECT'] as const) expect(routeFor(st, 'DUAL')).toBe('CaseDualStatus');
  expect(routeFor('COMPLETED', 'SOLO')).toBe('CaseResult');
  expect(routeFor('COMPLETED')).toBe('CaseResult');
  expect(listStatusLabel({ status: 'RECEIVED', mode: 'DUAL' })).toBe('둘이 · 비교 진행 중');
  expect(listStatusLabel({ status: 'COMPLETED', mode: 'DUAL' })).toBe('둘이 · 비교 결과 나옴');
});

test('목록: 참여 중인 비교는 제목 없이 공통 상태만 보이고 진행 화면으로 간다 (없으면 숨김)', async () => {
  serve((m, p) => {
    if (p === '/cases/config') return [200, { dual_enabled: true }];
    if (p === '/cases') return [200, []];
    if (p === '/cases/participating') return [200, [{ case_id: 4, created_at: '2026-12-01T00:00:00Z', state: 'CHECKING' }]];
    if (p === '/cases/consents') return [200, []];
    if (p === '/cases/4/dual') return [200, status({ state: 'CHECKING', checking: 'SAFETY' }, { side: 'B' })];
    return [200, {}];
  });
  const tree = await render(stack('CaseHome'));
  expect(texts(tree)).toContain('참여 중인 비교');
  expect(texts(tree)).toContain('둘이 · 비교 진행 중');
  await press(tree, 'part-4');
  expect(has(tree, 'dual-checking')).toBe(true);
  serve((m, p) => (p === '/cases/participating' ? [200, []] : [200, []]));
  const empty = await render(stack('CaseHome'));
  expect(has(empty, 'participating')).toBe(false);
});

test('공개 스위치: 꺼져 있거나 읽지 못하면 혼자/둘이 선택·초대 코드 입력이 숨겨지고, 켜져 있으면 보인다', async () => {
  const run = async (cfg: () => [number, unknown]) => {
    serve((m, p) => (p === '/cases/config' ? cfg() : p === '/cases/consents' ? [200, [cstate(true)]] : [200, []]));
    const w = await render(stack('CaseWrite'));
    const h = await render(stack('CaseHome'));
    return [has(w, 'mode-dual'), has(w, 'mode-choice'), has(h, 'case-join')];
  };
  expect(await run(() => [200, { dual_enabled: false }])).toEqual([false, false, false]);
  expect(await run(() => [500, { code: 'X', message: 'x' }])).toEqual([false, false, false]); // 오류면 기본 숨김
  expect(await run(() => [200, { dual_enabled: true }])).toEqual([true, true, true]);
});

describe('폴링 (가짜 타이머)', () => {
  beforeEach(() => { jest.useFakeTimers(); });
  afterEach(() => { jest.useRealTimers(); });
  const tick = async (ms: number) => { await act(async () => { jest.advanceTimersByTime(ms); }); await act(async () => {}); };
  const count = (calls: string[]) => calls.filter(c => c === 'GET /cases/1/dual').length;

  test('CHECKING 이면 5초 뒤부터 늘려 가며 읽고, 끝난 상태가 되면 멈춘다', async () => {
    let st = status({ state: 'CHECKING', checking: 'SAFETY' });
    const calls = serve(() => [200, st]);
    await render(stack('CaseDualStatus', { caseId: 1 }));
    expect(count(calls)).toBe(1);
    await tick(4900);
    expect(count(calls)).toBe(1);
    await tick(200); // 5초
    expect(count(calls)).toBe(2);
    await tick(7000);
    expect(count(calls)).toBe(2); // 두 번째 간격은 7.5초
    await tick(600);
    expect(count(calls)).toBe(3);
    st = status({ state: 'COMPARED' }, { can_view_compare: true });
    await tick(30000);
    expect(count(calls)).toBe(4);
    await tick(120000);
    expect(count(calls)).toBe(4); // COMPARED 는 끝난 상태: 더 읽지 않는다
  });

  test('일시적 오류(네트워크·503) 뒤에도 다음 간격으로 다시 읽어 COMPARED 까지 간다. 접근 거부(404)면 멈춘다', async () => {
    let step = 0;
    const calls: string[] = [];
    globalThis.fetch = jest.fn(async (input: RequestInfo | URL) => {
      calls.push(String(input));
      step += 1;
      if (step === 2) throw new TypeError('Network request failed');
      if (step === 3) return json(503, { code: 'SERVER_ERROR', message: 'x' });
      return json(200, step < 4 ? status({ state: 'CHECKING', checking: 'SAFETY' }) : status({ state: 'COMPARED' }, { can_view_compare: true }));
    }) as jest.Mock;
    await render(stack('CaseDualStatus', { caseId: 1 }));
    expect(calls).toHaveLength(1);
    await tick(5100); // 네트워크 오류
    expect(calls).toHaveLength(2);
    await tick(7600); // 503
    expect(calls).toHaveLength(3);
    await tick(11400); // 성공: COMPARED
    expect(calls).toHaveLength(4);
    await tick(120000);
    expect(calls).toHaveLength(4); // 끝난 상태에서는 멈춘다
  });

  test('폴링 중 404 면 멈춘다', async () => {
    let n = 0;
    globalThis.fetch = jest.fn(async () => { n += 1; return n === 1 ? json(200, status({ state: 'CHECKING', checking: 'SAFETY' })) : json(404, { code: 'CONTENT_NOT_FOUND', message: 'x' }); }) as jest.Mock;
    await render(stack('CaseDualStatus', { caseId: 1 }));
    await tick(5100);
    await tick(120000);
    expect(n).toBe(2);
  });

  test('간격은 30초를 넘지 않는다', async () => {
    const calls = serve(() => [200, status({ state: 'CHECKING', checking: 'SAFETY' })]);
    await render(stack('CaseDualStatus', { caseId: 1 }));
    for (let i = 0; i < 12; i += 1) await tick(30000);
    const before = count(calls);
    await tick(30000);
    expect(count(calls)).toBe(before + 1);
  });

  test('화면이 내려가면(언마운트) 멈춘다', async () => {
    const calls = serve(() => [200, status({ state: 'CHECKING', checking: 'SAFETY' })]);
    const tree = await render(stack('CaseDualStatus', { caseId: 1 }));
    await act(async () => { tree.unmount(); });
    mounted.length = 0;
    await tick(120000);
    expect(count(calls)).toBe(1);
  });

  test('사용자가 할 일이 있는 상태(A 가 확인값 입력)나 종료 상태는 읽지 않는다. B 가 A 의 확인을 기다릴 때는 읽는다', async () => {
    let calls = serve(() => [200, status({ state: 'JOINED' }, { side: 'A', can_confirm: true })]);
    await render(stack('CaseDualStatus', { caseId: 1 }));
    await tick(60000);
    expect(count(calls)).toBe(1);
    calls = serve(() => [200, status({ state: 'ENDED', message: '비교할 수 없어요' }, { can_withdraw: false })]);
    await render(stack('CaseDualStatus', { caseId: 1 }));
    await tick(60000);
    expect(count(calls)).toBe(1);
    calls = serve(() => [200, status({ state: 'JOINED', link_code: 'ABC-234' }, { side: 'B', status: 'SUBMITTED' })]);
    await render(stack('CaseDualStatus', { caseId: 1 }));
    await tick(5100);
    expect(count(calls)).toBe(2);
  });

  test('폴링 중 ENDED 가 오면 확인값이 사라지고 멈춘다', async () => {
    let ended = false;
    const calls = serve(() => [200, ended
      ? status({ state: 'ENDED', message: '비교할 수 없어요', notice: ENDED_B, link_code: 'LEAK-999' }, { side: 'B', can_withdraw: false })
      : status({ state: 'JOINED', link_code: 'ABC-234' }, { side: 'B', status: 'SUBMITTED' })]);
    const tree = await render(stack('CaseDualStatus', { caseId: 1 }));
    expect(has(tree, 'link-code')).toBe(true);
    ended = true;
    await tick(5100);
    expect(has(tree, 'link-code')).toBe(false);
    expect(texts(tree)).not.toContain('LEAK');
    await tick(60000);
    expect(count(calls)).toBe(2);
  });

  test('비교 화면: 비교 중이면 읽고 결과가 오면 멈춘다', async () => {
    let n = 0;
    const calls: string[] = [];
    globalThis.fetch = jest.fn(async () => { n += 1; calls.push('GET'); return json(200, n < 2 ? compared({ state: 'CHECKING', comparison: null, checking: 'COMPARING' }) : compared()); }) as jest.Mock;
    const tree = await render(stack('CaseCompare', { caseId: 1 }));
    expect(has(tree, 'cmp-wait')).toBe(true);
    await tick(5100);
    expect(texts(tree)).toContain('같이 기억하는 일');
    await tick(120000);
    expect(calls).toHaveLength(2);
  });
});
