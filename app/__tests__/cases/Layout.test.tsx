/**
 * 사연 화면 배치: 접기, 고지문, 단계 표시, 코칭 체크, 웹의 판정단과 겹치지 않는 결과, 색 규칙
 * @format
 */
import { Platform, Share, Text } from 'react-native';
import ReactTestRenderer, { act } from 'react-test-renderer';

import { tokens } from '../../src/api/tokens';
import { Stack } from '../../src/community/Stack';
import { CaseCoaching } from '../../src/screens/cases/CaseCoaching';
import { CaseQuestions } from '../../src/screens/cases/CaseQuestions';
import { ResultView } from '../../src/screens/cases/CaseResult';
import { CaseWrite } from '../../src/screens/cases/CaseWrite';
import { ConsentCard } from '../../src/screens/cases/Consent';
import { ShareCodeButton } from '../../src/screens/cases/dualShared';
import { ErrorText, OptionRow } from '../../src/screens/cases/parts';

declare const __dirname: string;
jest.mock('react-native-safe-area-context', () => require('react-native-safe-area-context/jest/mock').default);

type Tree = ReactTestRenderer.ReactTestRenderer;
const texts = (tree: Tree) =>
  tree.root.findAll(n => (n.type as unknown) === 'Text').map(n => [n.props.children].flat().join('')).join('|');
const has = (tree: Tree, testID: string) => tree.root.findAllByProps({ testID }).length > 0;
const mounted: Tree[] = [];
afterEach(async () => { await act(async () => { mounted.splice(0).forEach(t => t.unmount()); }); });
async function render(el: React.ReactElement) {
  let tree: Tree;
  await act(async () => { tree = ReactTestRenderer.create(el); });
  await act(async () => {});
  mounted.push(tree!);
  return tree!;
}
const press = async (tree: Tree, testID: string) => {
  await act(async () => { tree.root.findAll(n => n.props.testID === testID && n.props.onPress)[0].props.onPress(); });
  await act(async () => {});
};
const change = async (tree: Tree, testID: string, v: string) => {
  await act(async () => { tree.root.findByProps({ testID }).props.onChangeText(v); });
};
/** 화면에 실제로 그려진 요소의 접근성 값 */
const host = (tree: Tree, testID: string) => tree.root.findAll(n => typeof n.type === 'string' && n.props.testID === testID)[0].props;

const sent: { key: string; body: any }[] = [];
function serve(routes: Record<string, unknown>) {
  sent.length = 0;
  globalThis.fetch = jest.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const req = input instanceof Request ? input : new Request(String(input), init);
    const key = `${req.method} ${new URL(req.url).pathname.replace('/api/v1', '')}`;
    const text = req.method === 'GET' ? '' : await req.text();
    sent.push({ key, body: text ? JSON.parse(text) : undefined });
    return new Response(JSON.stringify(routes[key] ?? {}), { status: 200, headers: { 'Content-Type': 'application/json' } });
  }) as jest.Mock;
}
beforeEach(async () => { await tokens.set({ access: 'dev', refresh: '' }); });

const NOTICE = {
  title: 'AI 처리 동의', purpose: '목적: 사연 정리', items: ['제목', '사연 내용'], masking: '가림: 이름', recipient: '받는 곳: AI 회사', country: '이전 국가: 미국',
  transfer_time_method: '이전 시기: 분석할 때', period: '보유 기간: 삭제할 때까지', retention: '제공자 보관: 30일', refusal: '동의하지 않아도 돼요', withdrawal: '언제든 철회할 수 있어요',
  safety_alert: '위험 신호는 운영자에게 전해요', participation_record: '종료 기록은 30일 보관해요',
};
const NOTICE_BODY = ['사연 정리', '사연 내용', 'AI 회사', '미국', '분석할 때', '삭제할 때까지', '30일', '동의하지 않아도 돼요', '언제든 철회할 수 있어요', '위험 신호는 운영자에게 전해요', '종료 기록은 30일 보관해요'];
const consent = (agreed: boolean) => ({
  kind: 'CASE_AI_PROCESSING' as const, current_version: 'v1', notice: NOTICE, agreed, agreed_version: agreed ? 'v1' : null, agreed_at: agreed ? '2026-12-22T00:00:00Z' : null,
});

test('사연 쓰기: 접었다 펴도 쓴 글이 남고, 접힌 채로 보내도 본문에 들어간다', async () => {
  serve({ 'GET /cases/config': { dual_enabled: false }, 'GET /cases/consents': [consent(true)], 'POST /cases': { id: 1, status: 'RECEIVED' } });
  const tree = await render(<Stack initial={{ name: 'CaseWrite' }} screens={{ CaseWrite: () => <CaseWrite />, CaseQuestions: () => <Text>GO</Text> }} />);
  expect(has(tree, 'f-own')).toBe(false);
  await press(tree, 'open-own');
  expect(host(tree, 'open-own').accessibilityState?.expanded).toBe(true);
  await change(tree, 'f-own', '서운했어요');
  await press(tree, 'open-own');
  expect(has(tree, 'f-own')).toBe(false);
  expect(texts(tree)).toContain('적음');
  await press(tree, 'open-own');
  expect(tree.root.findByProps({ testID: 'f-own' }).props.value).toBe('서운했어요');
  await press(tree, 'open-own');

  expect(texts(tree)).toContain('제목과 무슨 일이 있었는지 적어 주세요.');
  await change(tree, 'f-title', '제목');
  await change(tree, 'f-event', '있었던 일');
  expect(has(tree, 'submit-hint')).toBe(false);
  await press(tree, 'case-submit');
  expect(sent.find(x => x.key === 'POST /cases')?.body).toMatchObject({ title: '제목', event: '있었던 일', own_view: '서운했어요' });
});

test('고지문: 동의 전에는 전문이 펼쳐져 있고, 동의한 뒤에는 접힌 채 언제든 다시 볼 수 있다', async () => {
  const before = await render(<ConsentCard st={consent(false)} checked={false} onToggle={() => {}} testPrefix="c" />);
  for (const line of NOTICE_BODY) expect(texts(before)).toContain(line);
  expect(host(before, 'c-check').accessibilityState?.checked).toBe(false);

  const after = await render(<ConsentCard st={consent(true)} checked={false} onToggle={() => {}} onWithdraw={() => {}} testPrefix="c" />);
  expect(texts(after)).not.toContain('AI 회사');
  expect(has(after, 'c-withdraw')).toBe(true); // 접혀 있어도 철회는 바로 누를 수 있다
  await act(async () => { after.root.findAll(n => n.props.label === '고지문 보기' && n.props.onPress)[0].props.onPress(); });
  for (const line of NOTICE_BODY) expect(texts(after)).toContain(line);
});

test("고지문: 서버가 '해당 없음' 이라고 준 항목도 이름과 함께 보인다", async () => {
  const none = { ...NOTICE, country: '해당 없음', transfer_time_method: '해당 없음' };
  const tree = await render(<ConsentCard st={{ ...consent(false), notice: none }} checked={false} onToggle={() => {}} testPrefix="c" />);
  expect(texts(tree)).toContain('이전 국가|해당 없음|이전 시기·방법|해당 없음');
  const filled = await render(<ConsentCard st={consent(false)} checked={false} onToggle={() => {}} testPrefix="c" />);
  expect(texts(filled)).toContain('이전 국가|미국|'); // 서버 문장에 이름이 있으면 두 번 쓰지 않는다
});

test('고르기: 웹에서는 Space 로도 한 번 눌리고, 앱에는 키 처리를 붙이지 않는다', async () => {
  const onPress = jest.fn();
  const row = <OptionRow role="checkbox" label="동의" selected={false} onPress={onPress} testID="o" />;
  expect(host(await render(row), 'o').onKeyDown).toBeUndefined();
  const os = jest.replaceProperty(Platform, 'OS', 'web' as any);
  const { onKeyDown } = host(await render(row), 'o');
  os.restore();
  const key = (nativeEvent: object) => { const preventDefault = jest.fn(); onKeyDown({ nativeEvent, preventDefault }); return preventDefault.mock.calls.length; };
  expect(key({ key: ' ' })).toBe(1);
  expect(key({ key: ' ', repeat: true })).toBe(1); // 누르고 있어도 다시 바뀌지 않는다
  expect(key({ key: 'Enter' })).toBe(0); // Enter 는 react-native-web 이 이미 눌러 준다
  expect(onPress).toHaveBeenCalledTimes(1);
});

test('추가 질문: 지금 단계와 질문 번호를 알려 준다', async () => {
  const turn = (seq: number, answered: boolean) => ({ seq, topic: 't', question: `질문 ${seq}번`, answer: answered ? '답' : null, answer_unknown: false, answered });
  serve({ 'GET /cases/1/questions': { status: 'QUESTIONING', max_questions: 5, turns: [turn(1, true), turn(2, false)], pending_seq: 2, can_skip: true, disclaimer: 'd' } });
  const tree = await render(<Stack initial={{ name: 'Q' }} screens={{ Q: () => <CaseQuestions params={{ caseId: 1 }} /> }} />);
  expect(tree.root.findAllByProps({ accessibilityLabel: '4단계 중 2단계, 추가 질문' }).length).toBeGreaterThan(0);
  expect(texts(tree)).toContain('질문 2 / 최대 5');
});

test('코칭: 누르면 지금과 반대 값을 보내고, 서버 응답대로 체크가 바뀐다', async () => {
  const plan = (done: boolean) => ({ id: 3, case_id: 1, behavior: 'B', label: '바로 말하기', status: 'ACTIVE', note: null, steps: [{ idx: 0, text: '한 문장으로 말해요', done }, { idx: 1, text: '적어 봐요', done: false }] });
  const routes: Record<string, unknown> = { 'GET /cases/1/coaching': { case_status: 'COMPLETED', coaching_status: { status: 'READY' }, note: 'n', plans: [plan(false)] } };
  serve(routes);
  const tree = await render(<Stack initial={{ name: 'C' }} screens={{ C: () => <CaseCoaching params={{ caseId: 1 }} /> }} />);
  for (const done of [true, false]) {
    routes['POST /coaching/3/checks/0'] = plan(done);
    await press(tree, 'check-3-0');
    expect(sent.filter(x => x.key === 'POST /coaching/3/checks/0').pop()?.body).toEqual({ done });
    expect(host(tree, 'check-3-0').accessibilityState?.checked).toBe(done);
    expect(texts(tree)).toContain(`2개 중 ${done ? 1 : 0}개 했어요`);
  }
});

test('결과: 화면 위에 판정단이 있으면 관점·점수를 되풀이하지 않고, 읽는 법과 바탕 진술은 남긴다', async () => {
  const res = {
    id: 1, status: 'COMPLETED', disclaimer: 'd', coaching_status: { status: 'READY' }, breakup_advice: null,
    analyses: [{ persona_code: 'REALITY', display_name: '싸장훈', body: { headline: '한마디', points: [], advice: '', limits: '' } }],
    verdict: {
      result: 'SCORED', rubric_version: 'r1', responsibility_a: 60, responsibility_b: 40, trash_a: 30, self_ground_idx: [0], limits: '한계 문구', areas: [],
      grounds: [{ text: '늦었어요', basis: 'STATED', quote: '30분 늦었고' }],
    },
  } as any;
  const app = await render(<ResultView r={res} />);
  for (const id of ['persona-body', 'responsibility', 'self-score', 'self-score-grounds', 'limits']) expect(has(app, id)).toBe(true);

  const web = await render(<ResultView r={res} judgesAbove onCoaching={() => {}} />);
  for (const id of ['persona-body', 'responsibility', 'self-score', 'trash-a']) expect(has(web, id)).toBe(false);
  expect(texts(web)).not.toMatch(/\d+%|30점/);
  expect(texts(web)).toContain('이 사건에서 A 쪽 책임 비중이 조금 더 커 보여요.');
  expect(texts(web)).toContain('상대와 비교하지 않아요');
  for (const id of ['self-score-grounds', 'grounds', 'limits', 'go-coaching']) expect(has(web, id)).toBe(true);
});

test('초대 코드 공유: 공유 창이 없으면 복사하고, 어떻게 됐는지 알려 준다. 창을 그냥 닫은 것은 실패가 아니다', async () => {
  const share = jest.spyOn(Share, 'share');
  const writeText = jest.fn(async () => {});
  const nav = Object.getOwnPropertyDescriptor(globalThis, 'navigator');
  Object.defineProperty(globalThis, 'navigator', { configurable: true, value: { clipboard: { writeText } } });
  try {
    share.mockRejectedValue(Object.assign(new Error('closed'), { name: 'AbortError' }));
    const tree = await render(<ShareCodeButton code="AB-12" />);
    await press(tree, 'invite-copy');
    expect(writeText).not.toHaveBeenCalled();
    expect(has(tree, 'invite-copied')).toBe(false);

    share.mockRejectedValue(new Error('Share is not supported in this browser'));
    await press(tree, 'invite-copy');
    expect(writeText).toHaveBeenCalledWith('AB-12');
    expect(texts(tree)).toContain('코드를 복사했어요.');

    writeText.mockRejectedValue(new Error('denied'));
    await press(tree, 'invite-copy');
    expect(texts(tree)).toContain('복사하지 못했어요.');
  } finally {
    share.mockRestore();
    if (nav) Object.defineProperty(globalThis, 'navigator', nav); else delete (globalThis as any).navigator;
  }
});

test('오류: 화면 읽기 프로그램에 바로 알리고, 다시 불러올 수 있을 때만 버튼을 준다', async () => {
  const onRetry = jest.fn();
  const tree = await render(<ErrorText message="불러오지 못했어요" onRetry={onRetry} retryID="again" />);
  expect(tree.root.findAll(n => typeof n.type === 'string' && n.props.accessibilityRole === 'alert')).toHaveLength(1);
  await press(tree, 'again');
  expect(onRetry).toHaveBeenCalledTimes(1);
  expect(texts(await render(<ErrorText message="보내지 못했어요" />))).not.toContain('다시 불러오기');
  expect((await render(<ErrorText message={null} />)).toJSON()).toBeNull();
});

test('색: 웹이 궁궐 색으로 바꿔 주는 코드만 쓴다', () => {
  const fs = jest.requireActual('fs');
  const dir = `${__dirname}/../../src/screens/cases`;
  const allowed = ['#3b5bdb', '#1f2328', '#656d76', '#e5e7eb', '#ffffff', '#fff', '#f1f3f5', '#eef1fb', '#c92a2a', '#e67700'];
  const wrong = (fs.readdirSync(dir) as string[]).filter(f => /\.tsx?$/.test(f)).flatMap(f => {
    const src: string = fs.readFileSync(`${dir}/${f}`, 'utf8');
    const hex = (src.match(/#[0-9a-fA-F]{3,8}\b/g) ?? []).filter(c => !allowed.includes(c.toLowerCase()));
    return [...hex, ...(src.match(/rgba?\(|hsla?\(|gradient|shadow\w*:|elevation:/gi) ?? [])].map(c => `${f}: ${c}`);
  });
  expect(wrong).toEqual([]);
});
