/**
 * 플러스(세 사람 이상 사연): 스위치, 잠김 → 결제 → 이어 쓰기, 인원 입력, 402, 취소, 사람별 책임 비중
 * @format
 */
import { StrictMode } from 'react';
import { Alert, BackHandler, Platform, Text } from 'react-native';
import ReactTestRenderer, { act } from 'react-test-renderer';

import { tokens } from '../../src/api/tokens';
import { Stack } from '../../src/community/Stack';
import { EXAMPLE } from '../../src/screens/cases/CaseCast';
import { CaseHome } from '../../src/screens/cases/CaseHome';
import { MIN_BUSY_MS } from '../../src/screens/cases/CasePlus';
import { ResultView } from '../../src/screens/cases/CaseResult';
import { CaseWrite } from '../../src/screens/cases/CaseWrite';
import { parkedDraft } from '../../src/screens/cases/draft';
import { isLegacyRubric, nameTags, PEOPLE_NOTES, peopleSumText, peopleText } from '../../src/screens/cases/labels';
import { AiResultView } from '../../src/screens/cases/PublicDetail';

jest.mock('react-native-safe-area-context', () => require('react-native-safe-area-context/jest/mock').default);

type Tree = ReactTestRenderer.ReactTestRenderer;
const textsIn = (node: ReactTestRenderer.ReactTestInstance) =>
  node.findAll(n => (n.type as unknown) === 'Text').map(n => [n.props.children].flat().join('')).join('|');
const texts = (tree: Tree) => textsIn(tree.root);
const has = (tree: Tree, testID: string) => tree.root.findAllByProps({ testID }).length > 0;
/** 화면에 실제로 그려진 요소 */
const host = (tree: Tree, testID: string) => tree.root.findAll(n => typeof n.type === 'string' && n.props.testID === testID)[0];
const checked = (tree: Tree, testID: string) => host(tree, testID).props.accessibilityState?.checked;
const value = (tree: Tree, testID: string) => tree.root.findByProps({ testID }).props.value;
const mounted: Tree[] = [];
afterEach(async () => {
  jest.useRealTimers();
  await act(async () => { mounted.splice(0).forEach(t => t.unmount()); });
});
async function render(el: React.ReactElement) {
  let tree: Tree;
  await act(async () => { tree = ReactTestRenderer.create(el); });
  await act(async () => {});
  mounted.push(tree!);
  return tree!;
}
const button = (tree: Tree, testID: string) => tree.root.findAll(n => n.props.testID === testID && n.props.onPress)[0].props;
const press = async (tree: Tree, testID: string) => {
  await act(async () => { button(tree, testID).onPress(); });
  await act(async () => {});
};
const change = async (tree: Tree, testID: string, v: string) => {
  await act(async () => { tree.root.findByProps({ testID }).props.onChangeText(v); });
};

const PLAN = { name: '시시비비 플러스', price: 4900, period_days: 30, free_people: 2, max_people: 10 };
const NOTICE = {
  title: '고지', purpose: 'p', items: ['i'], masking: 'm', recipient: 'r', country: 'c', transfer_time_method: 't', period: 'pe', retention: 'rt', refusal: 'rf', withdrawal: 'w',
};
const CONSENT = { kind: 'CASE_AI_PROCESSING', current_version: 'v1', notice: NOTICE, agreed: true, agreed_version: 'v1', agreed_at: '2026-12-22T00:00:00Z' };

/** 서버 흉내: 결제하면 회원이 되고, 취소하면 풀리고, 회원이 아니면 3명 이상 사연을 402 로 거절한다. */
function serve({ config = { dual_enabled: true, plus_enabled: true } as object, active = false } = {}) {
  const sv = {
    active, method: 'CARD', failCheckout: 0, sent: [] as { key: string; body: any }[],
    instead: {} as Record<string, () => Promise<[number, unknown] | void>>, // 그 요청만 늦추거나(값 없이 끝나면 평소 답) 다른 답을 준다
  };
  const state = () => ({
    enabled: true, active: sv.active, plan: PLAN,
    membership: sv.active ? { approval_no: 'AP-1234', method: sv.method, price: 4900, paid_at: '2026-12-23T05:05:00Z', expires_at: '2027-01-22T05:05:00Z' } : null,
  });
  const answer = (key: string, body: any): [number, unknown] => {
    switch (key) {
      case 'GET /cases/config': return [200, config];
      case 'GET /cases/consents': return [200, [CONSENT]];
      case 'GET /cases/plus': return [200, state()];
      case 'POST /cases/plus/checkout':
        if (sv.failCheckout) { sv.failCheckout -= 1; return [500, { code: 'INTERNAL_ERROR', message: '' }]; }
        sv.active = true; sv.method = body.method;
        return [201, state()];
      case 'POST /cases/plus/cancel': sv.active = false; return [200, state()];
      case 'POST /cases':
        if ((body.headcount ?? 2) > 2 && !sv.active) return [402, { code: 'PLUS_REQUIRED', message: '' }];
        return [201, { id: 5, status: 'RECEIVED', title: body.title, created_at: '', disclaimer: '' }];
      default: return key.startsWith('GET') ? [200, []] : [200, {}];
    }
  };
  globalThis.fetch = jest.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const req = input instanceof Request ? input : new Request(String(input), init);
    const key = `${req.method} ${new URL(req.url).pathname.replace('/api/v1', '')}`;
    const text = req.method === 'GET' ? '' : await req.text();
    const body = text ? JSON.parse(text) : undefined;
    sv.sent.push({ key, body });
    const [status, out] = (await sv.instead[key]?.()) ?? answer(key, body);
    return new Response(JSON.stringify(out), { status, headers: { 'Content-Type': 'application/json' } });
  }) as jest.Mock;
  return sv;
}
const sentTo = (sv: ReturnType<typeof serve>, key: string) => sv.sent.filter(x => x.key === key);
beforeEach(async () => { await tokens.set({ access: 'dev', refresh: '' }); });

const SCREENS = { CaseHome: () => <CaseHome />, CaseWrite: () => <CaseWrite />, CaseQuestions: () => <Text>GO</Text>, CaseInvite: () => <Text>INVITE</Text> };
const open = (name: keyof typeof SCREENS) => render(<Stack initial={{ name }} screens={SCREENS} />);
const closeAll = () => act(async () => { mounted.splice(0).forEach(t => t.unmount()); }); // 로그아웃 등으로 화면이 통째로 내려감

/** 결제 버튼을 누르고(times 번) 승인 중 화면이 끝날 때까지 기다린다. */
async function pay(tree: Tree, times = 1) {
  jest.useFakeTimers();
  const { onPress } = button(tree, 'pay-submit');
  await act(async () => { for (let i = 0; i < times; i += 1) onPress(); });
  await act(async () => { await jest.advanceTimersByTimeAsync(MIN_BUSY_MS - 100); });
  expect(has(tree, 'plus-busy')).toBe(true); // 응답이 바로 와도 승인 중 화면을 잠깐은 보여 준다
  await act(async () => { await jest.advanceTimersByTimeAsync(200); });
  jest.useRealTimers();
}

describe('스위치', () => {
  test('꺼져 있으면(값 없음 포함) 인원 선택도 입구도 없고, 플러스 상태를 묻지 않는다', async () => {
    for (const config of [{ dual_enabled: true }, { dual_enabled: true, plus_enabled: false }]) {
      const sv = serve({ config, active: true });
      const home = await open('CaseHome');
      expect(has(home, 'plus-entry')).toBe(false);
      const tree = await open('CaseWrite');
      expect(has(tree, 'mode-choice')).toBe(true);
      expect(has(tree, 'cast-choice')).toBe(false);
      expect(has(tree, 'cast-dropped')).toBe(false);
      expect(has(tree, 'guide-ab')).toBe(true);
      expect(texts(tree)).not.toContain('플러스');
      await change(tree, 'f-title', '제목');
      await change(tree, 'f-event', '내용');
      await press(tree, 'case-submit');
      expect(sentTo(sv, 'POST /cases')[0].body).toEqual({ title: '제목', event: '내용' });
      expect(sentTo(sv, 'GET /cases/plus')).toHaveLength(0);
    }
  });

  test('켜져도 둘만 나오는 사연은 지금과 똑같은 글을 보낸다 (headcount 없음)', async () => {
    const sv = serve({ active: true });
    const tree = await open('CaseWrite');
    expect(checked(tree, 'cast-two')).toBe(true);
    expect(has(tree, 'guide-ab')).toBe(true);
    expect(has(tree, 'f-headcount')).toBe(false);
    await change(tree, 'f-title', '제목');
    await change(tree, 'f-event', '내용');
    await press(tree, 'case-submit');
    expect(sentTo(sv, 'POST /cases')[0].body).toEqual({ title: '제목', event: '내용' });
  });
});

describe('잠김에서 결제까지', () => {
  test('셋 이상을 누르면 플러스 화면 → 결제(두 번 눌러도 한 번) → 돌아오면 글과 선택이 그대로다', async () => {
    const sv = serve();
    const tree = await open('CaseWrite');
    expect(has(tree, 'plus-lock')).toBe(true);
    await change(tree, 'f-title', '내 제목');
    await change(tree, 'f-event', '내가 쓴 글');
    await press(tree, 'open-own');
    await change(tree, 'f-own', '내 생각');

    await press(tree, 'cast-many');
    expect(has(tree, 'f-title')).toBe(false);
    expect(texts(tree)).toContain('월 4,900원');
    expect(texts(tree)).toContain('2명까지|10명까지'); // 비교표의 한 줄
    await press(tree, 'plus-start');
    expect(tree.root.findAll(n => (n.type as unknown) === 'TextInput')).toHaveLength(0); // 카드번호·전화번호를 받는 칸이 없다
    expect(button(tree, 'pay-submit').disabled).toBe(true); // 자동 결제에 동의해야 한다
    await press(tree, 'pay-PHONE');
    await press(tree, 'pay-agree');
    await pay(tree, 2);

    expect(sentTo(sv, 'POST /cases/plus/checkout').map(x => x.body)).toEqual([{ method: 'PHONE', agreed: true }]);
    const receipt = textsIn(tree.root.findByProps({ testID: 'plus-receipt' }));
    for (const part of ['AP-1234', '휴대폰 결제', '4,900원', '2026년 12월 23일', '2027년 1월 22일']) expect(receipt).toContain(part);

    await press(tree, 'plus-write');
    expect(checked(tree, 'cast-many')).toBe(true);
    expect(has(tree, 'plus-lock')).toBe(false);
    expect([value(tree, 'f-title'), value(tree, 'f-event')]).toEqual(['내 제목', '내가 쓴 글']);
    await change(tree, 'f-headcount', '4');
    await press(tree, 'case-submit');
    expect(sentTo(sv, 'POST /cases')[0].body).toEqual({ title: '내 제목', event: '내가 쓴 글', own_view: '내 생각', headcount: 4 });
    expect(texts(tree)).toContain('GO');
  });

  test('결제하지 않고 돌아와도 글이 남고, 선택은 둘만 그대로다', async () => {
    serve();
    const tree = await open('CaseWrite');
    await change(tree, 'f-event', '내가 쓴 글');
    await press(tree, 'cast-many');
    await press(tree, 'plus-close');
    expect(value(tree, 'f-event')).toBe('내가 쓴 글');
    expect(checked(tree, 'cast-two')).toBe(true);
    expect(parkedDraft()).toBeNull();
  });

  test("플러스 화면에서 위쪽 '뒤로' 를 눌러 글쓰기가 닫혀도 사연 홈에서 이어 쓸 수 있고, 다른 곳에는 글이 남지 않는다", async () => {
    serve();
    const tree = await open('CaseHome');
    await press(tree, 'case-new');
    await change(tree, 'f-title', '내 제목');
    await change(tree, 'f-event', '내가 쓴 글');
    await press(tree, 'cast-many');
    await press(tree, 'nav-back');
    expect(texts(tree)).toContain('쓰던 사연 이어 쓰기');
    expect(parkedDraft()).toBeNull(); // 홈 화면이 들고 있을 뿐이다
    await press(tree, 'case-new');
    expect([value(tree, 'f-title'), value(tree, 'f-event')]).toEqual(['내 제목', '내가 쓴 글']);
    expect(parkedDraft()).toBeNull();
    await press(tree, 'nav-back'); // 글쓰기에서 스스로 나가면 지금처럼 지워진다
    expect(texts(tree)).toContain('새 사연 쓰기');

    await press(tree, 'case-new');
    await change(tree, 'f-event', '내가 쓴 글');
    await press(tree, 'cast-many');
    await closeAll();
    expect(parkedDraft()).toBeNull();
  });

  test('결제가 실패하면 이유를 알리고, 고른 것을 지킨 채 다시 시도할 수 있다', async () => {
    const sv = serve();
    sv.failCheckout = 1;
    const tree = await open('CaseHome');
    await press(tree, 'plus-entry');
    await press(tree, 'plus-start');
    await press(tree, 'pay-EASY');
    await press(tree, 'pay-agree');
    await pay(tree);
    expect(textsIn(tree.root.findByProps({ testID: 'plus-failed' }))).toContain('잠시 후 다시 시도해 주세요.');
    expect(checked(tree, 'pay-EASY')).toBe(true);
    await pay(tree);
    expect(has(tree, 'plus-receipt')).toBe(true);
    expect(sentTo(sv, 'POST /cases/plus/checkout')).toHaveLength(2);
    await press(tree, 'plus-write');
    expect(has(tree, 'f-title')).toBe(true);
  });

  test('이용 중이면 영수증과 결제 취소를 보여 주고, 확인한 뒤에만 취소하며, 취소하면 다시 잠긴다', async () => {
    const sv = serve({ active: true });
    const tree = await open('CaseHome');
    expect(textsIn(host(tree, 'plus-entry'))).toContain('이용 중');
    await press(tree, 'plus-entry');
    expect(texts(tree)).toContain('AP-1234');
    const alert = jest.spyOn(Alert, 'alert').mockImplementation(() => {});
    await press(tree, 'plus-cancel');
    expect(sentTo(sv, 'POST /cases/plus/cancel')).toHaveLength(0);
    const [, message, buttons] = alert.mock.calls[0];
    expect(message).toContain('바로 해지되고 4,900원은 환불 처리돼요');
    alert.mockRestore();
    await act(async () => { buttons!.find(b => b.style === 'destructive')!.onPress!(); });
    await act(async () => {});
    expect(sentTo(sv, 'POST /cases/plus/cancel')).toHaveLength(1);
    expect(has(tree, 'plus-refunded')).toBe(true);
    expect(has(tree, 'plus-start')).toBe(true);
    await press(tree, 'plus-close');
    expect(textsIn(host(tree, 'plus-entry'))).not.toContain('이용 중');
    await press(tree, 'case-new');
    expect(has(tree, 'plus-lock')).toBe(true);
  });

  test('안드로이드 뒤로 버튼: 결제 화면에서는 소개로, 소개에서는 쓰던 글로 돌아간다', async () => {
    serve();
    const os = jest.replaceProperty(Platform, 'OS', 'android' as any);
    const handlers: (() => boolean | null | undefined)[] = [];
    const add = jest.spyOn(BackHandler, 'addEventListener').mockImplementation((_, fn) => {
      handlers.push(fn as any);
      return { remove: () => { handlers.splice(handlers.indexOf(fn as any), 1); } } as any;
    });
    const back = async () => { await act(async () => { handlers[handlers.length - 1](); }); };
    const tree = await open('CaseWrite');
    await change(tree, 'f-event', '내가 쓴 글');
    await press(tree, 'cast-many');
    await press(tree, 'plus-start');
    await back();
    expect(has(tree, 'plus-start')).toBe(true);
    await back();
    expect(value(tree, 'f-event')).toBe('내가 쓴 글');
    add.mockRestore();
    os.restore();
  });
});

describe('셋 이상 쓰기', () => {
  async function many() {
    const sv = serve({ active: true });
    const tree = await open('CaseWrite');
    await press(tree, 'cast-many');
    await change(tree, 'f-title', '제목');
    await change(tree, 'f-event', '내용');
    return { sv, tree };
  }

  test('인원: 비었거나 3~10 밖이면 이유를 알리고 보내지 못한다. 2 이하는 무료 쪽으로 안내한다', async () => {
    const { sv, tree } = await many();
    expect(texts(tree)).toContain('자신과 연인, 그리고 제3자들까지 총 몇 명인가요?');
    const blocked = () => button(tree, 'case-submit').disabled;
    expect(blocked()).toBe(true);
    expect(textsIn(host(tree, 'submit-hint'))).toContain('몇 명');
    await change(tree, 'f-headcount', '11');
    expect(textsIn(host(tree, 'headcount-error'))).toContain('10명까지');
    expect(blocked()).toBe(true);
    for (const v of ['0', '1', '2']) {
      await change(tree, 'f-headcount', v);
      expect(textsIn(host(tree, 'headcount-few'))).toContain('둘이면 무료로 쓸 수 있어요');
      expect(blocked()).toBe(true);
    }
    await change(tree, 'f-headcount', '3명');
    expect(value(tree, 'f-headcount')).toBe('3'); // 숫자만 남긴다
    expect(blocked()).toBe(false);
    await change(tree, 'f-headcount', '10');
    expect(blocked()).toBe(false);
    await change(tree, 'f-headcount', '2');
    await press(tree, 'headcount-to-two');
    expect(checked(tree, 'cast-two')).toBe(true);
    await press(tree, 'case-submit');
    expect(sentTo(sv, 'POST /cases')[0].body.headcount).toBeUndefined();
  });

  test('이름 안내가 인원에 맞는 이름표로 바뀐다', async () => {
    const { tree } = await many();
    expect(has(tree, 'guide-ab')).toBe(false);
    expect(textsIn(tree.root.findByProps({ testID: 'guide-cast' }))).toContain('나는 A, 연인은 B, 다른 사람은 나온 순서대로 C, D…');
    expect(has(tree, 'name-tags')).toBe(false);
    await change(tree, 'f-headcount', '5');
    expect(textsIn(host(tree, 'name-tags'))).toBe('A 나|B 연인|C|D|E');
    expect(nameTags(10).join('')).toBe('ABCDEFGHIJ');
  });

  test('예시: 쓴 글이 있으면 물어보고 바꾸며, 비어 있으면 바로 채운다', async () => {
    const { tree } = await many();
    const alert = jest.spyOn(Alert, 'alert').mockImplementation(() => {});
    await press(tree, 'example-fill');
    expect(value(tree, 'f-event')).toBe('내용');
    const buttons = alert.mock.calls[0][2]!;
    await act(async () => { buttons.find(b => b.style === 'destructive')!.onPress!(); });
    expect([value(tree, 'f-title'), value(tree, 'f-event'), value(tree, 'f-headcount')]).toEqual([EXAMPLE.title, EXAMPLE.event, '3']);
    expect(has(tree, 'example-filled')).toBe(true);

    alert.mockClear();
    await change(tree, 'f-title', '');
    await change(tree, 'f-event', ' ');
    await press(tree, 'example-fill');
    expect(alert).not.toHaveBeenCalled();
    expect(value(tree, 'f-event')).toBe(EXAMPLE.event);
    alert.mockRestore();
  });

  test('둘이 쓰기로 바꾸면 인원을 묻지도 보내지도 않는다', async () => {
    const { sv, tree } = await many();
    await change(tree, 'f-headcount', '3');
    await press(tree, 'mode-dual');
    for (const id of ['cast-choice', 'guide-cast', 'cast-example']) expect(has(tree, id)).toBe(false);
    await press(tree, 'case-submit');
    expect(sentTo(sv, 'POST /cases')[0].body).toEqual({ title: '제목', event: '내용', mode: 'DUAL' });
  });

  test('보낼 때 회원이 아니면(402) 글을 지킨 채 플러스로 안내하고, 다시 시작하면 이어서 보낸다', async () => {
    const { sv, tree } = await many();
    await change(tree, 'f-headcount', '3');
    sv.active = false; // 다른 기기에서 취소했거나 기간이 끝났다
    await press(tree, 'case-submit');
    expect(has(tree, 'plus-expired')).toBe(true);
    await press(tree, 'plus-start');
    await press(tree, 'pay-agree');
    await pay(tree);
    await press(tree, 'plus-write');
    expect([value(tree, 'f-title'), value(tree, 'f-event'), value(tree, 'f-headcount')]).toEqual(['제목', '내용', '3']);
    expect(checked(tree, 'cast-many')).toBe(true);
    await press(tree, 'case-submit');
    expect(sentTo(sv, 'POST /cases').pop()?.body).toEqual({ title: '제목', event: '내용', headcount: 3 });
    expect(texts(tree)).toContain('GO');
  });

  /** 사연 홈에서 들어와 셋 이상 사연을 보냈고 응답은 아직이다. late() 를 부르면 402 가 도착한다. */
  async function sending() {
    const sv = serve({ active: true });
    const tree = await render(<StrictMode><Stack initial={{ name: 'CaseHome' }} screens={SCREENS} /></StrictMode>);
    await press(tree, 'case-new');
    await press(tree, 'cast-many');
    await change(tree, 'f-title', '앞 사람 제목');
    await change(tree, 'f-event', '앞 사람 글');
    await change(tree, 'f-headcount', '3');
    sv.active = false;
    let answer = () => {};
    const held = new Promise<void>(done => { answer = done; });
    sv.instead['POST /cases'] = () => held;
    await press(tree, 'case-submit');
    expect(sentTo(sv, 'POST /cases')).toHaveLength(1);
    const late = () => act(async () => { answer(); await new Promise<void>(done => { setTimeout(done, 20); }); });
    return { sv, tree, late };
  }

  test.each(["위쪽 '뒤로'", '로그아웃'])('보내는 중에 화면을 닫으면(%s) 늦게 온 402 가 쓰던 글을 다시 내놓지 않는다', async how => {
    const { sv, tree, late } = await sending();
    const listed = sentTo(sv, 'GET /cases').length;
    if (how === '로그아웃') await closeAll();
    else {
      await press(tree, 'nav-back');
      expect(sentTo(sv, 'GET /cases').length).toBeGreaterThan(listed); // 나온 홈은 목록을 다시 읽는다
    }
    await late();
    expect(parkedDraft()).toBeNull();
    await closeAll();
    // 같은 창에서 다른 회원이 들어왔다
    const home = await open('CaseHome');
    expect(texts(home)).toContain('새 사연 쓰기');
    expect(has(home, 'draft-drop')).toBe(false);
    await press(home, 'case-new');
    expect([value(home, 'f-title'), value(home, 'f-event')]).toEqual(['', '']);
    const write = await open('CaseWrite');
    expect([value(write, 'f-title'), value(write, 'f-event')]).toEqual(['', '']);
  });

  test("보내는 동안 고친 글도 402 뒤에 위쪽 '뒤로' 로 나왔을 때 그대로 이어진다", async () => {
    const { tree, late } = await sending();
    await change(tree, 'f-event', '보내는 동안 고친 글');
    await late();
    expect(has(tree, 'plus-expired')).toBe(true);
    await press(tree, 'nav-back');
    expect(parkedDraft()).toBeNull();
    await press(tree, 'case-new');
    expect([value(tree, 'f-title'), value(tree, 'f-event')]).toEqual(['앞 사람 제목', '보내는 동안 고친 글']);
  });

  /** 셋 이상(3명)으로 쓰다가 플러스 화면에서 위쪽 '뒤로' 로 나왔다. 서버를 set 으로 바꾼 뒤 이어 쓰기를 연다. */
  async function resume(set: (sv: ReturnType<typeof serve>) => void) {
    const { sv, tree, late } = await sending();
    await late();
    await press(tree, 'nav-back');
    sv.active = true;
    sv.sent.length = 0;
    set(sv);
    await press(tree, 'case-new');
    expect(value(tree, 'f-event')).toBe('앞 사람 글');
    return { sv, tree };
  }
  const hint = (tree: Tree) => textsIn(host(tree, 'submit-hint'));
  const blocked = (tree: Tree) => button(tree, 'case-submit').disabled;
  /** 막힌 것이 풀렸고, 적어 둔 인원이 함께 나간다 */
  const sendsThree = async (sv: ReturnType<typeof serve>, tree: Tree) => {
    expect(blocked(tree)).toBe(false);
    expect([has(tree, 'submit-hint'), has(tree, 'cast-retry'), has(tree, 'cast-dropped')]).toEqual([false, false, false]);
    expect([checked(tree, 'cast-many'), value(tree, 'f-headcount')]).toEqual([true, '3']);
    await press(tree, 'case-submit');
    expect(sentTo(sv, 'POST /cases').map(x => x.body)).toEqual([{ title: '앞 사람 제목', event: '앞 사람 글', headcount: 3 }]);
  };

  test.each(['GET /cases/config', 'GET /cases/plus'])('이어 쓰는 셋 이상 사연: %s 답이 늦으면 올 때까지 보내기를 막고 까닭을 알린다', async key => {
    let answer = () => {};
    const { sv, tree } = await resume(s => {
      const held = new Promise<void>(done => { answer = done; });
      s.instead[key] = () => held;
    });
    expect(blocked(tree)).toBe(true);
    expect(hint(tree)).toContain('확인하고 있어요');
    expect(has(tree, 'cast-retry')).toBe(false);
    await act(async () => { answer(); });
    await act(async () => {});
    await sendsThree(sv, tree);
  });

  test.each(['GET /cases/config', 'GET /cases/plus'])('이어 쓰는 셋 이상 사연: %s 를 못 읽으면 막고, 다시 불러와서 이어 보낼 수 있다', async key => {
    const { sv, tree } = await resume(s => { s.instead[key] = async () => [500, { code: 'INTERNAL_ERROR', message: '' }]; });
    for (let i = 0; i < 2; i += 1) { // 다시 불러와도 또 실패할 수 있다
      expect(blocked(tree)).toBe(true);
      expect(hint(tree)).toContain('확인하지 못했어요');
      if (i === 0) await press(tree, 'cast-retry');
    }
    delete sv.instead[key];
    await press(tree, 'cast-retry');
    await sendsThree(sv, tree);
  });

  test.each<[string, string, object]>([
    ['스위치가 꺼짐', 'GET /cases/config', { dual_enabled: true, plus_enabled: false }],
    ['스위치 값이 없음', 'GET /cases/config', { dual_enabled: true }],
    ['플러스 상태가 꺼짐', 'GET /cases/plus', { enabled: false, active: false, plan: PLAN, membership: null }],
  ])('이어 쓰는 셋 이상 사연: %s 이면 둘만 나오는 사연으로 바뀐 것을 알리고, 그대로 보낼 수 있다', async (_, key, body) => {
    const { sv, tree } = await resume(s => { s.instead[key] = async () => [200, body]; });
    expect(has(tree, 'cast-choice')).toBe(false);
    expect(textsIn(host(tree, 'cast-dropped'))).toContain('‘둘만 나와요’로 바꿨어요');
    await press(tree, 'mode-dual'); // 둘이 쓰기에는 상관없는 말이다
    expect(has(tree, 'cast-dropped')).toBe(false);
    await press(tree, 'mode-solo');
    expect(blocked(tree)).toBe(false);
    await press(tree, 'case-submit');
    expect(sentTo(sv, 'POST /cases').map(x => x.body)).toEqual([{ title: '앞 사람 제목', event: '앞 사람 글' }]);
  });

  test('둘만 나오는 사연은 스위치를 읽는 중이거나 못 읽어도 지금처럼 바로 보낸다', async () => {
    for (const reply of [new Promise<void>(() => {}), Promise.resolve<[number, unknown]>([500, { code: 'INTERNAL_ERROR', message: '' }])]) {
      const sv = serve();
      sv.instead['GET /cases/config'] = () => reply;
      const tree = await open('CaseWrite');
      await change(tree, 'f-title', '제목');
      await change(tree, 'f-event', '내용');
      expect([blocked(tree), has(tree, 'submit-hint'), has(tree, 'cast-retry'), has(tree, 'cast-dropped')]).toEqual([false, false, false, false]);
      await press(tree, 'case-submit');
      expect(sentTo(sv, 'POST /cases')[0].body).toEqual({ title: '제목', event: '내용' });
    }
  });
});

describe('결과', () => {
  const O = (label: string, percent: number, who = '친구', role = `${label}의 한 문장`) => ({ label, who, role, percent });
  const result = (a: number, b: number, others: object[], more: object = {}) => ({
    id: 1, status: 'COMPLETED', disclaimer: 'd', analyses: [], coaching_status: null,
    verdict: {
      result: 'SCORED', rubric_version: 'r2-g1', responsibility_a: a, responsibility_b: b, responsibility_others: 100 - a - b, others, trash_a: 20, self_ground_idx: [0],
      limits: '한계', areas: [], grounds: [{ text: '끊으라고 했어요', basis: 'STATED', quote: '끊으라고 했고' }], ...more,
    },
  }) as any;
  const rows = (tree: Tree) => tree.root.findAll(n => typeof n.type === 'string' && /^person-/.test(n.props.testID ?? '')).map(textsIn);

  test('세 사람: 이름표·관계·비율·한 문장을 모두 보여 주고, 나머지가 누구 몫인지 말한다', async () => {
    expect(isLegacyRubric('r2-g1')).toBe(false);
    const tree = await render(<ResultView r={result(15, 65, [O('C', 20, 'B의 친구', '약속을 가볍게 여겼어요.')])} />);
    expect(rows(tree)).toEqual(['A|나|15%', 'B|상대|65%', 'C|B의 친구|20%|약속을 가볍게 여겼어요.']);
    expect(texts(tree)).toContain('이 사건에서 B 쪽 책임 비중이 가장 커 보여요.');
    expect(texts(tree)).toContain('나 15%와 상대 65%를 뺀 나머지 20%는 C의 몫이에요. 모두 합치면 100%예요.');
    for (const line of PEOPLE_NOTES) expect(texts(tree).split(line)).toHaveLength(2); // 한 번씩만
    expect(PEOPLE_NOTES).toEqual(['제3자의 이야기는 글쓴이가 전한 내용만 보고 정리했어요.', '제3자의 몫이 있어도 A와 B가 스스로 한 선택은 그대로 돌아봐야 해요.']);
    expect(has(tree, 'self-score')).toBe(true);
    expect(texts(tree)).not.toContain('두 사람');
  });

  test('화면 위에 판정단이 있어도(웹) 제3자 몫은 사람별로 보여 준다', async () => {
    const tree = await render(<ResultView r={result(15, 65, [O('C', 20)])} judgesAbove />);
    expect(has(tree, 'score-guide')).toBe(true);
    expect(rows(tree)).toHaveLength(3);
    expect(has(tree, 'self-score-grounds')).toBe(true);
    expect(has(tree, 'trash-a')).toBe(false);
  });

  test('책임이 0% 인 제3자는 드러나지 않았다고 말하고, 막대에는 칸이 없다', async () => {
    const tree = await render(<ResultView r={result(40, 60, [O('C', 0, 'A의 친구', '서버 문장')])} />);
    expect(rows(tree)[2]).toBe('C|A의 친구|0%|이 갈등에 책임이 드러나지 않았어요.');
    expect(textsIn(host(tree, 'people-bar'))).toBe('A|B');
    expect(texts(tree)).toContain('나와 상대의 비율만으로 100%예요.');
  });

  test('열 사람·1% 단위: 모두 한 줄씩 나오고, 좁은 칸의 이름표는 묶는다. 입력한 인원보다 적게 와도 만들어 보이지 않는다', async () => {
    const small = [3, 3, 3, 3, 2, 2, 2, 2].map((n, i) => O('CDEFGHIJ'[i], n));
    const tree = await render(<ResultView r={result(40, 40, small)} />);
    expect(rows(tree)).toHaveLength(10);
    expect(textsIn(host(tree, 'people-bar'))).toBe('A|B|C~J');
    const wide = await render(<ResultView r={result(15, 15, [O('C', 40, '친구들'), O('D', 30)])} />);
    expect(rows(wide)).toHaveLength(4);
    expect(textsIn(host(wide, 'people-bar'))).toBe('A|B|C|D');
  });

  test('문구: 가장 큰 사람, 비슷한 사람들, 제3자들을 합친 몫', () => {
    const few = (...n: number[]) => n.map((percent, i) => ({ label: 'CDEFGHIJ'[i], percent }));
    expect(peopleText(15, 15, few(70))).toBe('이 사건에서 C 쪽 책임 비중이 가장 커 보여요.');
    expect(peopleText(40, 40, few(20))).toBe('이 사건에서 A·B 쪽 책임 비중이 비슷하게 커 보여요.');
    expect(peopleText(35, 35, few(30))).toBe('이 사건에서 모두의 책임 비중이 비슷해 보여요.');
    expect(peopleText(50, 50, few(0))).toBe('이 사건에서 두 사람의 책임 비중이 비슷해 보여요.');
    expect(peopleText(15, 15, few(9, 9, 9, 9, 9, 9, 8, 8))).toBe('이 사건에서는 다른 사람들의 책임을 합친 비중이 가장 커 보여요.');
    expect(peopleSumText(30, 45, few(25, 0))).toContain('나머지 25%는 C의 몫이에요');
  });

  test('두 사람 결과는 그대로다: 사람별 표시도 새 안내도 없다', async () => {
    const two = { responsibility_others: 0, others: [], rubric_version: 'r2' };
    for (const above of [false, true]) {
      const shape = (r: any) => render(<ResultView r={r} judgesAbove={above} />).then(t => JSON.stringify(t.toJSON()));
      const old = result(60, 40, [], two);
      delete old.verdict.others;
      delete old.verdict.responsibility_others;
      expect(await shape(result(60, 40, [], two))).toBe(await shape(old));
      const tree = await render(<ResultView r={result(60, 40, [], two)} judgesAbove={above} />);
      expect(has(tree, 'people-share')).toBe(false);
      expect(texts(tree)).toContain('이 사건에서 A 쪽 책임 비중이 조금 더 커 보여요.');
      expect(texts(tree)).toContain('작성자의 진술을 전제로 한 참고 값이에요.');
    }
  });

  test('공개 화면: 제3자 몫이 있으면 합이 100 이 되게 보여 주고, 없으면 지금과 같다', async () => {
    const ai = { result: 'SCORED', responsibility_a: 35, responsibility_b: 40, limits: 'l', disclaimer: 'd', note: 'n' };
    const three = texts(await render(<AiResultView ai={{ ...ai, responsibility_others: 25 }} disclaimer="d" />));
    expect(three).toContain('A 35%|B 40%|그 밖의 사람 25%');
    const nums = (three.match(/(\d+)%/g) ?? []).map(parseFloat);
    expect(nums.reduce((x, y) => x + y, 0)).toBe(100);
    const two = await render(<AiResultView ai={{ ...ai, responsibility_a: 60, responsibility_others: 0 }} disclaimer="d" />);
    expect(texts(two)).toContain('책임 비율 A 60% · B 40%');
    expect(has(two, 'public-share')).toBe(false);
  });
});
