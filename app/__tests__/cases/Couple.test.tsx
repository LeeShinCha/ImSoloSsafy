/**
 * 커플 연결(시시비비) 화면 테스트
 * @format
 */
import { Alert, AppState, BackHandler, Platform } from 'react-native';
import ReactTestRenderer, { act } from 'react-test-renderer';

import { tokens } from '../../src/api/tokens';
import { Stack } from '../../src/community/Stack';
import { rememberFeatureName } from '../../src/screens/cases/branding';
import { CaseHome } from '../../src/screens/cases/CaseHome';

jest.mock('react-native-safe-area-context', () => require('react-native-safe-area-context/jest/mock').default);

type Handler = (method: string, path: string, body: any) => [number, unknown];
const json = (status: number, body: unknown) =>
  new Response(status === 204 ? null : JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });

function serve(handler: Handler) {
  const calls: { m: string; p: string; body: any }[] = [];
  globalThis.fetch = jest.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const req = input instanceof Request ? input : new Request(String(input), init);
    const url = new URL(req.url);
    const path = url.pathname.replace('/api/v1', '') + url.search;
    const text = req.method === 'GET' ? '' : await req.text();
    const body = text ? JSON.parse(text) : undefined;
    calls.push({ m: req.method, p: path, body });
    const [status, out] = handler(req.method, path, body);
    return json(status, out);
  }) as jest.Mock;
  return calls;
}
const sent = (calls: { m: string; p: string; body: any }[], line: string) => calls.filter(c => `${c.m} ${c.p}` === line);

const texts = (tree: ReactTestRenderer.ReactTestRenderer) =>
  tree.root.findAll(n => typeof n.type === 'string' && (n.type as unknown) === 'Text').map(n => [n.props.children].flat().join('')).join('|');
const has = (tree: ReactTestRenderer.ReactTestRenderer, testID: string) => tree.root.findAllByProps({ testID }).length > 0;
const mounted: ReactTestRenderer.ReactTestRenderer[] = [];
afterEach(async () => { await act(async () => { mounted.splice(0).forEach(t => t.unmount()); }); jest.restoreAllMocks(); });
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
const isDisabled = (tree: ReactTestRenderer.ReactTestRenderer, testID: string) => !!tree.root.findByProps({ testID }).props.disabled;
beforeEach(async () => { await tokens.set({ access: 'dev', refresh: '' }); rememberFeatureName(null); });

/** Alert.alert 를 가로채 기록하고, answer 가 'ok' 면 마지막(확인) 버튼을 누른 것처럼 처리한다. */
function stubAlert(answer: 'ok' | 'cancel') {
  const shown: { title: string; message: string }[] = [];
  jest.spyOn(Alert, 'alert').mockImplementation((title, message, buttons) => {
    shown.push({ title: title ?? '', message: message ?? '' });
    if (answer === 'ok') buttons?.[buttons.length - 1]?.onPress?.();
  });
  return shown;
}

const SCREENS = { CaseHome: () => <CaseHome /> };
const home = () => <Stack initial={{ name: 'CaseHome' }} screens={SCREENS} />;

const NOTICE = {
  version: 'c-v1',
  notice: { title: '커플 연결 동의 (시시비비)', purpose: '목적 문구', items: ['항목 하나', '항목 둘'], ending: '끊으면 모두 삭제돼요.', limit: '캡처는 되돌릴 수 없어요.' },
};
const link = (o: any = {}) => ({ id: 7, state: 'ACTIVE', my_role: 'A', allowed_actions: ['END'], expires_at: null, ...o });
const QS = [
  { code: 'Q1', text: '첫 번째 질문', state: 'OPEN', my_answer: null, partner_answer: null },
  { code: 'Q2', text: '두 번째 질문', state: 'WAITING', my_answer: '내가 쓴 답', partner_answer: null },
  { code: 'Q3', text: '세 번째 질문', state: 'REVEALED', my_answer: '내 답 셋', partner_answer: '상대 답 셋' },
];
const share = (o: any = {}) => ({
  share_id: 11, item: 'VERDICT', state: 'PENDING', mine: true, case_id: 3, approval_version: 'av-1',
  summary: { areas: [{ code: 'COMM', name: '소통' }, { code: 'TRUST', name: '신뢰' }], limits: '서버 고정 한계 문구' }, decided_at: null, ...o,
});
const base = (o: Record<string, [number, unknown]> = {}): Handler => (m, p) => {
  const k = `${m} ${p}`;
  if (k in o) return o[k];
  if (k === 'GET /cases/config') return [200, { dual_enabled: false, couple_enabled: true, feature_name: '이름바뀜' }];
  if (k === 'GET /cases') return [200, []];
  if (k === 'GET /cases/participating') return [200, []];
  if (k === 'GET /couples/notice') return [200, NOTICE];
  if (k === 'GET /couples') return [200, []];
  return [200, {}];
};

test('진입: couple_enabled 가 false 이거나 없으면 버튼이 없고, true 면 서비스 이름과 함께 보인다', async () => {
  serve(base({ 'GET /cases/config': [200, { dual_enabled: true, couple_enabled: false }] }));
  let tree = await render(home());
  expect(has(tree, 'couple-entry')).toBe(false);
  serve(base({ 'GET /cases/config': [200, { dual_enabled: true }] }));
  tree = await render(home());
  expect(has(tree, 'couple-entry')).toBe(false);
  serve(base());
  tree = await render(home());
  expect(has(tree, 'couple-entry')).toBe(true);
  const inEntry = tree.root.findByProps({ testID: 'couple-entry' }).findAll(n => (n.type as unknown) === 'Text').map(n => n.props.children);
  expect(inEntry).toContain('이름바뀜 커플 연결');
});

test('진입: 스위치가 꺼져도 진행 중인 연결이 있으면 관리만 할 수 있다 (초대·참여 없음, 끊기 가능)', async () => {
  const off: [number, unknown] = [200, { dual_enabled: true, couple_enabled: false, feature_name: '이름바뀜' }];
  const calls = serve(base({ 'GET /cases/config': off, 'GET /couples': [200, [link()]], 'GET /couples/7': [200, link()], 'GET /couples/7/shares': [200, []], 'GET /couples/7/answers': [200, []], 'DELETE /couples/7': [204, null] }));
  let tree = await render(home());
  expect(texts(tree)).toContain('이름바뀜 커플 연결 관리');
  await press(tree, 'couple-entry');
  expect(has(tree, 'couple-manage-only')).toBe(true);
  await press(tree, 'couple-7');
  const shown = stubAlert('ok');
  await press(tree, 'couple-end');
  expect(shown[0].message).toContain('저절로 켜지지 않아요');
  expect(sent(calls, 'DELETE /couples/7')).toHaveLength(1);
  // 끝난 연결만 있으면 입구가 없고, 목록이 실패해도 숨긴다
  serve(base({ 'GET /cases/config': off, 'GET /couples': [200, [link({ state: 'ENDED', allowed_actions: [] })]] }));
  tree = await render(home());
  expect(has(tree, 'couple-entry')).toBe(false);
  serve(base({ 'GET /cases/config': off, 'GET /couples': [500, { code: 'X', message: '오류' }] }));
  tree = await render(home());
  expect(has(tree, 'couple-entry')).toBe(false);
});

test('관리만 할 때 상세 화면: 서버가 받지 않는 확정·공유·답변은 없고, 보기와 거두기는 된다', async () => {
  const off: [number, unknown] = [200, { couple_enabled: false }];
  serve(base({
    'GET /cases/config': off, 'GET /couples': [200, [link()]], 'GET /couples/7': [200, link()],
    'GET /couples/7/shares': [200, [share({ share_id: 31, state: 'PENDING', mine: true }), share({ share_id: 32, state: 'APPROVED', mine: true })]],
    'GET /couples/7/answers': [200, { notice: '안내', questions: QS }],
  }));
  let tree = await render(home());
  await press(tree, 'couple-entry');
  await press(tree, 'couple-7');
  expect(has(tree, 'couple-view-only')).toBe(true);
  expect(has(tree, 'share-approve-31')).toBe(false);
  expect(texts(tree)).not.toContain('공유할 사연 고르기');
  expect(has(tree, 'share-revoke-31')).toBe(true);
  expect(has(tree, 'share-revoke-32')).toBe(true);
  await press(tree, 'couple-tab-questions');
  expect(texts(tree)).toContain('지금은 답할 수 없어요.');
  expect(has(tree, 'cq-input-Q1')).toBe(false);
  expect(has(tree, 'cq-submit-Q1')).toBe(false);
  expect(texts(tree)).toContain('지금은 상대의 답을 볼 수 없어요');
  expect(texts(tree)).not.toContain('상대가 아직 답하지 않았어요');
  // 확인 대기 중: 확인 번호 입력 없이 거절만 남는다
  const wait = link({ state: 'PENDING', allowed_actions: ['CONFIRM', 'DECLINE'] });
  serve(base({ 'GET /cases/config': off, 'GET /couples': [200, [wait]], 'GET /couples/7': [200, wait] }));
  tree = await render(home());
  await press(tree, 'couple-entry');
  await press(tree, 'couple-7');
  expect(has(tree, 'couple-confirm-code')).toBe(false);
  expect(has(tree, 'couple-decline')).toBe(true);
});

test('관리만 할 때는 연결이 끝나도 초대·참여 버튼이 생기지 않는다', async () => {
  serve(base({ 'GET /cases/config': [200, { couple_enabled: false }], 'GET /couples': [200, [link()]] }));
  const tree = await render(home());
  serve(base({ 'GET /cases/config': [200, { couple_enabled: false }], 'GET /couples': [200, []] }));
  await press(tree, 'couple-entry');
  expect(has(tree, 'couple-invite')).toBe(false);
  expect(has(tree, 'couple-join')).toBe(false);
});

test('서비스 이름은 config 의 feature_name 을 제목에 쓴다', async () => {
  serve(base());
  const tree = await render(home());
  await press(tree, 'couple-entry');
  expect(texts(tree)).toContain('이름바뀜 · 커플 연결');
  expect(texts(tree)).not.toContain('시시비비 · ');
});

test('초대: 고지문에 동의하기 전에는 코드를 만들 수 없고, 동의하면 notice_version 과 함께 요청해 코드·만료·취소가 보인다', async () => {
  const calls = serve(base({
    'POST /couples/invites': [201, { invite_id: 5, code: 'INVITECODE12', expires_at: '2030-01-01T00:00:00Z' }],
    'DELETE /couples/invites/5': [204, null],
  }));
  const tree = await render(home());
  await press(tree, 'couple-entry');
  await press(tree, 'couple-invite');
  expect(texts(tree)).toContain('항목 하나');
  expect(isDisabled(tree, 'couple-invite-issue')).toBe(true);
  await press(tree, 'couple-invite-issue');
  expect(sent(calls, 'POST /couples/invites')).toHaveLength(0);
  await press(tree, 'couple-consent-check');
  expect(isDisabled(tree, 'couple-invite-issue')).toBe(false);
  await press(tree, 'couple-invite-issue');
  expect(sent(calls, 'POST /couples/invites')[0].body).toEqual({ notice_version: 'c-v1' });
  expect(tree.root.findByProps({ testID: 'couple-invite-code' }).props.children).toBe('INVITECODE12');
  expect(has(tree, 'couple-invite-expiry')).toBe(true);
  expect(has(tree, 'invite-copy')).toBe(true);
  await press(tree, 'couple-invite-cancel');
  expect(sent(calls, 'DELETE /couples/invites/5')).toHaveLength(1);
  expect(has(tree, 'couple-invite-code')).toBe(false);
  // 앞 코드를 만들 때 쓴 체크로 새 코드를 만들지 않는다
  expect(isDisabled(tree, 'couple-invite-issue')).toBe(true);
  await press(tree, 'couple-invite-issue');
  expect(sent(calls, 'POST /couples/invites')).toHaveLength(1);
});

test('고지문 버전이 바뀌면(CONSENT_VERSION_INVALID) 고지문을 다시 받고 동의 체크를 푼다', async () => {
  let version = 'c-v1';
  const calls = serve((m, p, b) => {
    if (m === 'GET' && p === '/couples/notice') return [200, { ...NOTICE, version }];
    if (m === 'POST' && p === '/couples/invites') { version = 'c-v2'; return [422, { code: 'CONSENT_VERSION_INVALID', message: 'x', current_version: 'c-v2' }]; }
    return base()(m, p, b);
  });
  const tree = await render(home());
  await press(tree, 'couple-entry');
  await press(tree, 'couple-invite');
  await press(tree, 'couple-consent-check');
  await press(tree, 'couple-invite-issue');
  expect(sent(calls, 'GET /couples/notice')).toHaveLength(2);
  expect(texts(tree)).toContain('고지문이 바뀌었어요');
  expect(texts(tree)).toContain('고지문 버전 c-v2');
  expect(isDisabled(tree, 'couple-invite-issue')).toBe(true);
  expect(has(tree, 'couple-invite-code')).toBe(false);
});

test('참여: 코드와 notice_version 을 보내고, 확인 코드를 한 번만 보여 주며 안내 문구가 있다', async () => {
  const calls = serve(base({ 'POST /couples/invites/redeem': [200, { link_id: 9, state: 'PENDING', confirmation_code: 'CONF123' }] }));
  const tree = await render(home());
  await press(tree, 'couple-entry');
  await press(tree, 'couple-join');
  await change(tree, 'couple-join-code', ' ABCD ');
  expect(isDisabled(tree, 'couple-join-submit')).toBe(true);
  await press(tree, 'couple-consent-check');
  await press(tree, 'couple-join-submit');
  expect(sent(calls, 'POST /couples/invites/redeem')[0].body).toEqual({ code: 'ABCD', notice_version: 'c-v1' });
  expect(tree.root.findByProps({ testID: 'couple-confirmation-code' }).props.children).toBe('CONF123');
  expect(texts(tree)).toContain('상대(A)에게 이 확인 코드를 알려 주세요 — 다시 볼 수 없어요');
  // 돌아갔다 다시 들어와도 코드는 보이지 않는다
  await press(tree, 'couple-join-back');
  expect(texts(tree)).not.toContain('CONF123');
  await press(tree, 'couple-join');
  expect(has(tree, 'couple-confirmation-code')).toBe(false);
});

test('참여 실패는 서버 문구를 보여 주고 확인 코드는 없다', async () => {
  serve(base({ 'POST /couples/invites/redeem': [404, { code: 'COUPLE_INVITE_INVALID', message: 'x' }] }));
  const tree = await render(home());
  await press(tree, 'couple-entry');
  await press(tree, 'couple-join');
  await change(tree, 'couple-join-code', 'BAD');
  await press(tree, 'couple-consent-check');
  await press(tree, 'couple-join-submit');
  expect(texts(tree)).toContain('초대 코드를 확인해 주세요');
  expect(has(tree, 'couple-confirmation-code')).toBe(false);
});

test('A 확인: PENDING 이고 CONFIRM 이 허용될 때만 확인 코드 입력이 보이고, 동의·코드를 보내 ACTIVE 가 된다', async () => {
  const calls = serve(base({
    'GET /couples': [200, [link({ state: 'PENDING', allowed_actions: ['CONFIRM', 'DECLINE'], expires_at: '2030-01-01T00:00:00Z' })]],
    'GET /couples/7': [200, link({ state: 'PENDING', allowed_actions: ['CONFIRM', 'DECLINE'], expires_at: '2030-01-01T00:00:00Z' })],
    'POST /couples/7/confirm': [200, link()],
    'GET /couples/7/shares': [200, []],
  }));
  const tree = await render(home());
  await press(tree, 'couple-entry');
  expect(texts(tree)).toContain('확인 대기 중');
  expect(has(tree, 'couple-invite')).toBe(false); // 진행 중 연결이 있으면 새 초대·참여를 숨긴다
  await press(tree, 'couple-7');
  expect(isDisabled(tree, 'couple-confirm-submit')).toBe(true);
  await press(tree, 'couple-consent-check');
  await change(tree, 'couple-confirm-code', 'CONF123');
  await press(tree, 'couple-confirm-submit');
  expect(sent(calls, 'POST /couples/7/confirm')[0].body).toEqual({ confirmation_code: 'CONF123', notice_version: 'c-v1' });
  expect(tree.root.findByProps({ testID: 'couple-link-state' }).props.children).toBe('연결됨');
  expect(has(tree, 'couple-confirm-code')).toBe(false);
});

test('B 는 PENDING 에서 확정 입력 없이 기다리는 안내와 거절만 보이고, 거절은 삭제 안내 대화상자 확인 뒤에만 보낸다', async () => {
  const pending = link({ state: 'PENDING', my_role: 'B', allowed_actions: ['DECLINE'] });
  const calls = serve(base({ 'GET /couples': [200, [pending]], 'GET /couples/7': [200, pending], 'POST /couples/7/decline': [204, null] }));
  const tree = await render(home());
  await press(tree, 'couple-entry');
  await press(tree, 'couple-7');
  expect(has(tree, 'couple-confirm-code')).toBe(false);
  expect(has(tree, 'couple-waiting')).toBe(true);
  let shown = stubAlert('cancel');
  await press(tree, 'couple-decline');
  expect(shown[0].message).toContain('삭제돼요');
  expect(sent(calls, 'POST /couples/7/decline')).toHaveLength(0);
  shown = stubAlert('ok');
  await press(tree, 'couple-decline');
  expect(sent(calls, 'POST /couples/7/decline')).toHaveLength(1);
});

test('해제(END): 대화상자에서 공유·답변 삭제를 알리고 확인해야 DELETE 한다', async () => {
  const calls = serve(base({
    'GET /couples': [200, [link()]], 'GET /couples/7': [200, link()], 'GET /couples/7/shares': [200, []], 'DELETE /couples/7': [204, null],
  }));
  const tree = await render(home());
  await press(tree, 'couple-entry');
  await press(tree, 'couple-7');
  const shown = stubAlert('cancel');
  await press(tree, 'couple-end');
  expect(shown[0].message).toContain('공유한 항목과 두 분의 답변이 모두 삭제돼요');
  expect(sent(calls, 'DELETE /couples/7')).toHaveLength(0);
  stubAlert('ok');
  await press(tree, 'couple-end');
  expect(sent(calls, 'DELETE /couples/7')).toHaveLength(1);
});

const openShares = async (extra: Record<string, [number, unknown]> = {}) => {
  const calls = serve(base({
    'GET /couples': [200, [link()]], 'GET /couples/7': [200, link()],
    'GET /cases': [200, [
      { id: 3, status: 'COMPLETED', title: '끝난 사연', created_at: '2026-01-01T00:00:00Z', mode: 'SOLO' },
      { id: 4, status: 'COMPLETED', title: '둘이 사연', created_at: '2026-01-01T00:00:00Z', mode: 'DUAL' },
      { id: 5, status: 'QUESTIONING', title: '진행 중', created_at: '2026-01-01T00:00:00Z' },
    ]],
    'GET /couples/7/shares': [200, []],
    ...extra,
  }));
  const tree = await render(home());
  await press(tree, 'couple-entry');
  await press(tree, 'couple-7');
  return { tree, calls };
};

test('공유: 끝난 혼자 사연만 후보이고, 미리보기는 서버가 준 그대로 보이며, 승인은 approval_version 을 보낸다', async () => {
  const { tree, calls } = await openShares({
    'POST /couples/7/shares': [201, share()],
    'POST /couples/7/shares/11/approve': [200, share({ state: 'APPROVED', approval_version: null, decided_at: '2026-01-02T00:00:00Z' })],
  });
  expect(has(tree, 'share-case-3')).toBe(true);
  expect(has(tree, 'share-case-4')).toBe(false);
  expect(has(tree, 'share-case-5')).toBe(false);
  await press(tree, 'share-preview-3');
  expect(sent(calls, 'POST /couples/7/shares')[0].body).toEqual({ case_id: 3, item: 'VERDICT' });
  expect(texts(tree)).toContain('소통');
  expect(texts(tree)).toContain('신뢰');
  expect(tree.root.findByProps({ testID: 'share-limits-11' }).props.children).toBe('서버 고정 한계 문구');
  expect(sent(calls, 'POST /couples/7/shares/11/approve')).toHaveLength(0);
  await press(tree, 'share-approve-11');
  expect(sent(calls, 'POST /couples/7/shares/11/approve')[0].body).toEqual({ approval_version: 'av-1' });
  expect(texts(tree)).toContain('내가 공유 중');
  expect(has(tree, 'share-approve-11')).toBe(false);
  expect(has(tree, 'share-case-3')).toBe(false); // 이미 공유한 사연은 후보에서 빠진다
});

test('공유 승인이 낡았으면(COUPLE_SHARE_STALE) 목록을 다시 받아 새 미리보기로 바꾸고, 다시 승인하면 새 approval_version 을 보낸다', async () => {
  let ver = 'av-1';
  const calls = serve((m, p, b) => {
    if (m === 'GET' && p === '/couples/7/shares') return [200, [share({ approval_version: ver })]];
    if (m === 'POST' && p === '/couples/7/shares/11/approve') {
      if (b.approval_version === 'av-1') { ver = 'av-2'; return [409, { code: 'COUPLE_SHARE_STALE', message: 'x' }]; }
      return [200, share({ state: 'APPROVED', approval_version: null })];
    }
    if (m === 'GET' && p === '/couples') return [200, [link()]];
    if (m === 'GET' && p === '/couples/7') return [200, link()];
    return base()(m, p, b);
  });
  const tree = await render(home());
  await press(tree, 'couple-entry');
  await press(tree, 'couple-7');
  await press(tree, 'share-approve-11');
  expect(sent(calls, 'POST /couples/7/shares/11/approve')[0].body).toEqual({ approval_version: 'av-1' });
  expect(sent(calls, 'GET /couples/7/shares').length).toBeGreaterThanOrEqual(2);
  expect(texts(tree)).toContain('내용이 바뀌었어요');
  await press(tree, 'share-approve-11');
  expect(sent(calls, 'POST /couples/7/shares/11/approve')[1].body).toEqual({ approval_version: 'av-2' });
  expect(texts(tree)).toContain('내가 공유 중');
});

test('공유 불가(COUPLE_SHARE_UNAVAILABLE)는 쉬운 문구로 보인다', async () => {
  const { tree } = await openShares({ 'POST /couples/7/shares': [409, { code: 'COUPLE_SHARE_UNAVAILABLE', message: 'x' }] });
  await press(tree, 'share-preview-3');
  expect(texts(tree)).toContain('이 사연은 지금 공유할 수 없어요');
  expect(has(tree, 'share-mine-11')).toBe(false);
});

test('내 공유와 상대 공유를 구분해 보이고, 내 공유는 확인 뒤에 거둔다', async () => {
  const mine = share({ state: 'APPROVED', approval_version: null });
  const theirs = share({ share_id: 12, mine: false, case_id: null, state: 'APPROVED', approval_version: null });
  const { tree, calls } = await openShares({
    'GET /couples/7/shares': [200, [mine, theirs]], 'DELETE /couples/7/shares/11': [204, null],
  });
  expect(has(tree, 'share-theirs-12')).toBe(true);
  expect(has(tree, 'share-revoke-12')).toBe(false);
  stubAlert('cancel');
  await press(tree, 'share-revoke-11');
  expect(sent(calls, 'DELETE /couples/7/shares/11')).toHaveLength(0);
  stubAlert('ok');
  await press(tree, 'share-revoke-11');
  expect(sent(calls, 'DELETE /couples/7/shares/11')).toHaveLength(1);
  expect(has(tree, 'share-mine-11')).toBe(false);
  expect(has(tree, 'share-theirs-12')).toBe(true);
});

test('연결이 없어지면(COUPLE_NOT_FOUND) 목록으로 돌아가 다시 읽고 안내한다', async () => {
  const { tree, calls } = await openShares({ 'GET /couples/7/shares': [404, { code: 'COUPLE_NOT_FOUND', message: 'x' }] });
  expect(has(tree, 'couple-info')).toBe(true);
  expect(has(tree, 'couple-link')).toBe(false);
  expect(sent(calls, 'GET /couples').length).toBeGreaterThanOrEqual(2);
});

test('COUPLE_DISABLED 면 연결 화면을 닫고 사용할 수 없다는 안내만 보인다', async () => {
  serve(base({ 'GET /couples': [403, { code: 'COUPLE_DISABLED', message: 'x' }] }));
  const tree = await render(home());
  await press(tree, 'couple-entry');
  expect(has(tree, 'couple-disabled')).toBe(true);
  expect(has(tree, 'couple-invite')).toBe(false);
});

const openQuestions = async (extra: Record<string, [number, unknown]> = {}) => {
  const calls = serve(base({
    'GET /couples': [200, [link()]], 'GET /couples/7': [200, link()], 'GET /couples/7/shares': [200, []],
    'GET /couples/7/answers': [200, { notice: '둘 다 답해야 보여요', questions: QS }],
    ...extra,
  }));
  const tree = await render(home());
  await press(tree, 'couple-entry');
  await press(tree, 'couple-7');
  await press(tree, 'couple-tab-questions');
  return { tree, calls };
};

test('질문: 상대 답은 공개된 질문에서만 보이고, 내가 답했지만 상대가 안 했으면 기다림 문구가 보인다', async () => {
  const { tree } = await openQuestions();
  expect(has(tree, 'cq-input-Q1')).toBe(true);
  expect(has(tree, 'cq-partner-Q1')).toBe(false);
  expect(has(tree, 'cq-partner-Q2')).toBe(false);
  expect(tree.root.findByProps({ testID: 'cq-state-Q2' }).props.children).toBe('상대가 아직 답하지 않았어요');
  expect(tree.root.findByProps({ testID: 'cq-partner-Q3' }).props.children).toBe('상대 답 셋');
  expect(tree.root.findByProps({ testID: 'cq-mine-Q2' }).props.children).toBe('내가 쓴 답');
});

test('질문 제출: 고칠 수 없다는 확인 뒤에만 PUT 하고, 제출 뒤에는 입력이 사라지고 답이 최종으로 보인다', async () => {
  let answered = false;
  const calls = serve((m, p, b) => {
    if (m === 'GET' && p === '/couples/7/answers') {
      return [200, { notice: 'n', questions: answered ? [{ ...QS[0], state: 'WAITING', my_answer: '내 첫 답' }] : [QS[0]] }];
    }
    if (m === 'PUT' && p === '/couples/7/answers/Q1') { answered = true; return [200, { question_code: 'Q1', saved: true, safety: null }]; }
    if (m === 'GET' && p === '/couples') return [200, [link()]];
    if (m === 'GET' && p === '/couples/7') return [200, link()];
    if (m === 'GET' && p === '/couples/7/shares') return [200, []];
    return base()(m, p, b);
  });
  const tree = await render(home());
  await press(tree, 'couple-entry');
  await press(tree, 'couple-7');
  await press(tree, 'couple-tab-questions');
  await change(tree, 'cq-input-Q1', ' 내 첫 답 ');
  const cancelled = stubAlert('cancel');
  await press(tree, 'cq-submit-Q1');
  expect(cancelled[0].message).toContain('제출하면 고칠 수 없어요');
  expect(sent(calls, 'PUT /couples/7/answers/Q1')).toHaveLength(0);
  expect(has(tree, 'cq-input-Q1')).toBe(true);
  stubAlert('ok');
  await press(tree, 'cq-submit-Q1');
  expect(sent(calls, 'PUT /couples/7/answers/Q1')).toHaveLength(1);
  expect(has(tree, 'cq-input-Q1')).toBe(false);
  expect(has(tree, 'cq-submit-Q1')).toBe(false); // 첫 제출이 최종: 다시 낼 수 없다
  expect(tree.root.findByProps({ testID: 'cq-mine-Q1' }).props.children).toBe('내 첫 답');
  expect(has(tree, 'cq-partner-Q1')).toBe(false);
});

test('질문 제출 본문은 trim 한 답만 보낸다', async () => {
  const { tree, calls } = await openQuestions({ 'PUT /couples/7/answers/Q1': [200, { question_code: 'Q1', saved: true }] });
  await change(tree, 'cq-input-Q1', '  답입니다  ');
  stubAlert('ok');
  await press(tree, 'cq-submit-Q1');
  expect(sent(calls, 'PUT /couples/7/answers/Q1')[0].body).toEqual({ answer: '답입니다' });
});

test('saved:false 면 안전 안내 화면(SafetyView)을 보이고 답을 저장한 것으로 다루지 않는다', async () => {
  const { tree, calls } = await openQuestions({
    'PUT /couples/7/answers/Q1': [200, { question_code: 'Q1', saved: false, safety: { guidance: '안전 안내 문구', contacts: [{ name: '상담', contact: '1393' }] } }],
  });
  await change(tree, 'cq-input-Q1', '힘든 답');
  stubAlert('ok');
  await press(tree, 'cq-submit-Q1');
  expect(has(tree, 'couple-answer-safety')).toBe(true);
  expect(tree.root.findByProps({ testID: 'safety-guidance' }).props.children).toBe('안전 안내 문구');
  expect(texts(tree)).toContain('저장되지 않았어요');
  expect(texts(tree)).not.toContain('힘든 답');
  expect(sent(calls, 'GET /couples/7/answers')).toHaveLength(1); // 저장하지 않았으니 다시 읽지 않는다
  await press(tree, 'couple-answer-safety-back');
  expect(has(tree, 'cq-input-Q1')).toBe(true);
  expect((tree.root.findByProps({ testID: 'cq-input-Q1' }).props.value)).toBe('');
});

test('식별 정보가 담긴 답(COUPLE_ANSWER_IDENTIFIABLE)은 개인정보를 빼 달라고 안내하고 입력을 남긴다', async () => {
  const { tree } = await openQuestions({ 'PUT /couples/7/answers/Q1': [422, { code: 'COUPLE_ANSWER_IDENTIFIABLE', message: 'x' }] });
  await change(tree, 'cq-input-Q1', '010-1234-5678');
  stubAlert('ok');
  await press(tree, 'cq-submit-Q1');
  expect(texts(tree)).toContain('개인정보는 빼고');
  expect(has(tree, 'cq-input-Q1')).toBe(true);
  expect(tree.root.findByProps({ testID: 'cq-input-Q1' }).props.value).toBe('010-1234-5678');
});


test('새로고침: 연결 상태와 질문을 서버에서 다시 읽고, 상대가 뒤늦게 답한 내용이 같은 탭에서 보인다', async () => {
  setApp('active');
  let revealed = false;
  const calls = serve(base({
    'GET /couples': [200, [link()]], 'GET /couples/7': [200, link()], 'GET /couples/7/shares': [200, []],
  }));
  const inner = (globalThis.fetch as jest.Mock).getMockImplementation()!;
  globalThis.fetch = jest.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const req = input instanceof Request ? input : new Request(String(input), init);
    if (new URL(req.url).pathname.endsWith('/couples/7/answers')) {
      calls.push({ m: 'GET', p: '/couples/7/answers', body: undefined });
      const qs = QS.map(q => (q.code === 'Q2' && revealed ? { ...q, state: 'REVEALED', partner_answer: '늦게 온 상대 답' } : q));
      return json(200, { notice: '둘 다 답해야 보여요', questions: qs });
    }
    return inner(input, init);
  }) as jest.Mock;
  const tree = await render(home());
  await press(tree, 'couple-entry');
  await press(tree, 'couple-7');
  await press(tree, 'couple-tab-questions');
  expect(has(tree, 'cq-partner-Q2')).toBe(false);
  const linkReads = sent(calls, 'GET /couples/7').length;
  revealed = true;
  await press(tree, 'couple-refresh');
  expect(sent(calls, 'GET /couples/7').length).toBe(linkReads + 1);
  expect(tree.root.findByProps({ testID: 'cq-partner-Q2' }).props.children).toBe('늦게 온 상대 답');
});

/** 앱의 현재 상태(AppState.currentState)를 정한다: 복귀 처리는 탭을 다시 열기 직전에 이 값도 본다. */
const setApp = (v: string) => Object.defineProperty(AppState, 'currentState', { value: v, configurable: true });

/** AppState 'change' 리스너를 붙잡아 직접 쏜다. */
function captureAppState() {
  const handlers: ((s: string) => void)[] = [];
  jest.spyOn(AppState, 'addEventListener').mockImplementation(((_: string, h: any) => { handlers.push(h); return { remove: () => {} }; }) as any);
  return (st: string) => handlers.forEach(h => h(st));
}

test('앱 복귀: 최신 연결 상태를 먼저 확인하고, 아직 연결 중일 때만 상대 콘텐츠를 다시 보여 준다', async () => {
  const fire = captureAppState();
  let state = 'ACTIVE';
  const order: string[] = [];
  serve((m, p, b) => {
    const k = `${m} ${p}`;
    if (k === 'GET /couples/7') { order.push('link'); return [200, link({ state })]; }
    if (k === 'GET /couples/7/answers') { order.push('answers'); return [200, { notice: '둘 다 답해야 보여요', questions: QS }]; }
    return base({ 'GET /couples': [200, [link()]], 'GET /couples/7/shares': [200, []] })(m, p, b);
  });
  const tree = await render(home());
  await press(tree, 'couple-entry');
  await press(tree, 'couple-7');
  await press(tree, 'couple-tab-questions');
  expect(has(tree, 'cq-partner-Q3')).toBe(true);
  setApp('background');
  await act(async () => { fire('background'); });
  expect(has(tree, 'cq-partner-Q3')).toBe(false);  // 백그라운드에서는 상대 콘텐츠를 지운다
  order.length = 0;
  setApp('active');
  await act(async () => { fire('active'); });
  await act(async () => {});
  expect(order[0]).toBe('link');  // 연결 상태를 먼저 읽는다
  expect(has(tree, 'cq-partner-Q3')).toBe(true);  // 아직 ACTIVE 면 다시 보인다
  // 그사이 상대가 연결을 끊었다면 복귀해도 상대 콘텐츠는 보이지 않는다
  setApp('background');
  await act(async () => { fire('background'); });
  state = 'ENDED';
  order.length = 0;
  setApp('active');
  await act(async () => { fire('active'); });
  await act(async () => {});
  expect(order).toEqual(['link']);
  expect(has(tree, 'cq-partner-Q3')).toBe(false);
  expect(has(tree, 'couple-closed')).toBe(true);
});

test('앱 복귀 확인 중 다시 백그라운드로 가면: 늦게 온 ACTIVE 응답이 탭을 다시 열지 않고 상대 답변·공유도 요청하지 않는다', async () => {
  const fire = captureAppState();
  let release: (() => void) | null = null;
  let delay = false;
  const order: string[] = [];
  serve((m, p, b) => {
    const k = `${m} ${p}`;
    if (k === 'GET /couples/7') return [200, link({ state: 'ACTIVE' })];
    if (k === 'GET /couples/7/answers') return [200, { notice: '둘 다 답해야 보여요', questions: QS }];
    return base({ 'GET /couples': [200, [link()]], 'GET /couples/7/shares': [200, []] })(m, p, b);
  });
  const inner = (globalThis.fetch as jest.Mock).getMockImplementation()!;
  globalThis.fetch = jest.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const path = new URL(input instanceof Request ? input.url : String(input)).pathname.replace('/api/v1', '');
    if (path.startsWith('/couples/7')) order.push(path.replace('/couples/7', '') || 'link');
    if (delay && path === '/couples/7') await new Promise<void>(r => { release = r; });
    return inner(input, init);
  }) as jest.Mock;
  const tree = await render(home());
  await press(tree, 'couple-entry');
  await press(tree, 'couple-7');
  await press(tree, 'couple-tab-questions');
  expect(has(tree, 'cq-partner-Q3')).toBe(true);
  await act(async () => { fire('background'); });
  delay = true;
  order.length = 0;
  setApp('active');
  await act(async () => { fire('active'); });  // 복귀 확인 요청이 나갔고 응답은 아직 오지 않았다
  expect(order).toEqual(['link']);
  setApp('background');
  await act(async () => { fire('background'); });  // 응답 전에 다시 백그라운드
  await act(async () => { release!(); });  // 늦은 ACTIVE 응답
  await act(async () => {});
  expect(order).toEqual(['link']);  // 상대 답변·공유 요청 없음
  expect(has(tree, 'cq-partner-Q3')).toBe(false);
  expect(has(tree, 'couple-tabs')).toBe(false);
  expect(has(tree, 'couple-refresh')).toBe(true);  // 숨긴 채 새로고침 버튼만
  setApp('active');
});

test('수동 새로고침 중 백그라운드로 가면: 늦게 온 ACTIVE 응답이 탭을 다시 열지 않고 상대 답변·공유도 요청하지 않는다', async () => {
  const fire = captureAppState();
  let release: (() => void) | null = null;
  let delay = false;
  const order: string[] = [];
  serve((m, p, b) => {
    const k = `${m} ${p}`;
    if (k === 'GET /couples/7') return [200, link({ state: 'ACTIVE' })];
    if (k === 'GET /couples/7/answers') return [200, { notice: '둘 다 답해야 보여요', questions: QS }];
    return base({ 'GET /couples': [200, [link()]], 'GET /couples/7/shares': [200, []] })(m, p, b);
  });
  const inner = (globalThis.fetch as jest.Mock).getMockImplementation()!;
  globalThis.fetch = jest.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const path = new URL(input instanceof Request ? input.url : String(input)).pathname.replace('/api/v1', '');
    if (path.startsWith('/couples/7')) order.push(path.replace('/couples/7', '') || 'link');
    if (delay && path === '/couples/7') await new Promise<void>(r => { release = r; });
    return inner(input, init);
  }) as jest.Mock;
  const tree = await render(home());
  await press(tree, 'couple-entry');
  await press(tree, 'couple-7');
  await act(async () => { fire('background'); });  // 숨김 상태: 새로고침 버튼만 보인다
  expect(has(tree, 'couple-refresh')).toBe(true);
  delay = true;
  order.length = 0;
  await press(tree, 'couple-refresh');  // 수동 새로고침 요청이 나갔고 응답은 아직 오지 않았다
  expect(order).toEqual(['link']);
  setApp('background');
  await act(async () => { fire('background'); });  // 응답 전에 다시 백그라운드
  await act(async () => { release!(); });  // 늦은 ACTIVE 응답
  await act(async () => {});
  expect(order).toEqual(['link']);  // 상대 답변·공유 요청 없음
  expect(has(tree, 'couple-tabs')).toBe(false);
  expect(has(tree, 'couple-refresh')).toBe(true);
  setApp('active');
});

test('수동 새로고침: 앱이 active 이면 탭을 다시 연다', async () => {
  serve(base({ 'GET /couples': [200, [link()]], 'GET /couples/7': [200, link()], 'GET /couples/7/shares': [200, []] }));
  const fire = captureAppState();
  const tree = await render(home());
  await press(tree, 'couple-entry');
  await press(tree, 'couple-7');
  await act(async () => { fire('background'); });
  expect(has(tree, 'couple-tabs')).toBe(false);
  setApp('active');
  await press(tree, 'couple-refresh');
  expect(has(tree, 'couple-tabs')).toBe(true);
});

test('끝난 참여: B 가 종료된 참여를 사연 번호·상대 정보 없이 보고 치울 수 있다', async () => {
  let items = [{ id: 'rec-uuid-1', state: 'ENDED', ended_at: '2026-12-20T03:00:00Z' }];
  const calls = serve((m, p, b) => {
    if (m === 'GET' && p === '/cases/participating/ended') return [200, items];
    if (m === 'DELETE' && p === '/cases/participating/ended/rec-uuid-1') { items = []; return [204, null]; }
    return base()(m, p, b);
  });
  const tree = await render(home());
  expect(has(tree, 'participating-ended')).toBe(true);
  const t = texts(tree);
  expect(t).toContain('끝난 참여');
  expect(t).toContain('2026년 12월 20일 종료');
  expect(t).not.toMatch(/사연 \d|case|작성자|상대의/);
  expect(has(tree, 'ended-rec-uuid-1')).toBe(true);
  await press(tree, 'ended-dismiss-rec-uuid-1');
  expect(sent(calls, 'DELETE /cases/participating/ended/rec-uuid-1')).toHaveLength(1);
  expect(has(tree, 'participating-ended')).toBe(false);
});

test('AI 처리 고지: 운영자 전달과 종료 참여 기록 안내가 고지문에 보인다', async () => {
  const notice = {
    title: 'AI 분석 동의', purpose: 'p', items: ['i'], masking: 'm', recipient: 'r', country: 'c', transfer_time_method: 't', period: 'pe', retention: 're', refusal: 'rf', withdrawal: 'w',
    safety_alert: '번호와 위험 종류만 서비스 운영자에게 전달돼요', participation_record: '30일 동안 최소 기록만 남아요',
  };
  serve(base({ 'GET /cases/consents': [200, [{ kind: 'CASE_AI_PROCESSING', current_version: 'v2-20261222', notice, agreed: false, agreed_version: null, agreed_at: null }]] }));
  const tree = await render(home());
  await press(tree, 'consent-manage');
  await press(tree, 'cm-notice-CASE_AI_PROCESSING');
  expect(tree.root.findByProps({ testID: 'notice-safety-alert-CASE_AI_PROCESSING' }).props.children).toContain('운영자');
  expect(tree.root.findByProps({ testID: 'notice-participation-CASE_AI_PROCESSING' }).props.children).toContain('30일');
});

test('커플 화면의 뒤로: 화면 위에 있고, 안드로이드 뒤로 버튼도 한 단계씩만 돌아간다', async () => {
  serve(base({ 'GET /couples': [200, [link()]], 'GET /couples/7': [200, link()], 'GET /couples/7/shares': [200, []] }));
  const os = jest.replaceProperty(Platform, 'OS', 'android' as any);
  const handlers: (() => boolean | null | undefined)[] = [];
  jest.spyOn(BackHandler, 'addEventListener').mockImplementation((_, fn) => {
    handlers.push(fn as any);
    return { remove: () => { handlers.splice(handlers.indexOf(fn as any), 1); } } as any;
  });
  const back = async () => { await act(async () => { handlers[handlers.length - 1](); }); await act(async () => {}); };
  const tree = await render(home());
  await press(tree, 'couple-entry');
  await press(tree, 'couple-7');
  expect(has(tree, 'couple-link-back')).toBe(true);
  await back();
  expect(has(tree, 'couple-link-back')).toBe(false);
  expect(has(tree, 'couple-close')).toBe(true);
  await back();
  expect(has(tree, 'couple-close')).toBe(false);
  expect(has(tree, 'couple-entry')).toBe(true);
  os.restore();
});
