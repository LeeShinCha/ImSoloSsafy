/**
 * 구현점 3 화면 테스트 (fetch 를 가짜로 바꿔 서버 응답을 흉내 낸다)
 * @format
 */
import { Text } from 'react-native';
import ReactTestRenderer, { act } from 'react-test-renderer';

import { DISCLAIMER } from '../src/api/cases';
import { tokens } from '../src/api/tokens';
import { Stack } from '../src/nav/Stack';
import { CasePublish } from '../src/screens/cases/CasePublish';
import { CaseQuestions } from '../src/screens/cases/CaseQuestions';
import { CaseResult } from '../src/screens/cases/CaseResult';
import { PublicDetail } from '../src/screens/cases/PublicDetail';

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
afterEach(async () => {
  await act(async () => { mounted.splice(0).forEach(t => t.unmount()); });
});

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

beforeEach(async () => {
  await tokens.set({ access: 'dev', refresh: '' });
});

const NOTICE = {
  title: '고지문 제목', purpose: '목적 문구', items: ['항목1'], masking: '가림 문구', recipient: 'Anthropic(Claude API) — 처리 위탁·국외 이전',
  country: '이전 국가: <확정 필요>', transfer_time_method: '이전 시기·방법: <확정 필요>', period: '보유·이용 기간: <확정 필요>',
  retention: '제공자 계약 조건 확정 후 안내 <확정 필요>', refusal: '거부 문구', withdrawal: '철회 문구',
};
const cstate = (kind: string, agreed: boolean, agreed_version: string | null = agreed ? 'draft-1' : null) => ({
  kind, current_version: 'draft-1', notice: NOTICE, agreed, agreed_version, agreed_at: agreed ? '2026-01-01T00:00:00Z' : null,
});
const analyses = [
  { persona_code: 'REALITY', display_name: '현실 직진러', body: { headline: '사실부터 볼게요', points: [{ claim: '약속 시간이 늦었어요', basis: 'STATED', evidence: '한 시간 늦었다' }], advice: '먼저 사과해 보세요', limits: '한쪽 진술이에요' } },
  { persona_code: 'MIND', display_name: '마음 해석가', body: { headline: '마음을 볼게요', points: [], advice: '', limits: '' } },
];
const scored = {
  id: 1, status: 'COMPLETED', disclaimer: DISCLAIMER, analyses,
  verdict: { result: 'SCORED', responsibility_a: 40, responsibility_b: 60, trash_a: 35, limits: '작성자 진술만 바탕이에요', areas: [],
    grounds: [{ text: 'B가 연락을 끊었어요', basis: 'STATED', ref: 'S:event', quote: '연락이 끊겼다' }, { text: 'B는 바빴을 수 있어요', basis: 'INFERRED' }] },
  coaching_status: { status: 'READY', code: null },
};
const stack = (name: string, params: any, screens: any) => <Stack initial={{ name, params }} screens={screens} />;

test('결과: 캐릭터 탭, 책임 비율, 본인 지수, 근거 배지·인용, 한계, 고정 안내', async () => {
  serve(() => [200, scored]);
  const tree = await render(stack('CaseResult', { caseId: 1 }, { CaseResult: ({ params }: any) => <CaseResult params={params} /> }));
  const t = texts(tree);
  expect(t).toContain('현실 직진러');
  expect(t).toContain('A(나) 40%');
  expect(t).toContain('내 지수: 35점');
  expect(t).toContain('“연락이 끊겼다”');
  expect(has(tree, 'badge-STATED')).toBe(true);
  expect(has(tree, 'badge-INFERRED')).toBe(true);
  expect(t).toContain('작성자 진술만 바탕이에요');
  expect(t).toContain(DISCLAIMER);
  await press(tree, 'tab-MIND');
  expect(texts(tree)).toContain('마음을 볼게요');
});

test('결과: 판단 보류(DEFERRED)에도 점수 없이 고정 안내가 보인다', async () => {
  serve(() => [200, { ...scored, status: 'DEFERRED', verdict: { ...scored.verdict, result: 'DEFERRED', responsibility_a: null, responsibility_b: null, trash_a: null } }]);
  const tree = await render(stack('CaseResult', { caseId: 1 }, { CaseResult: ({ params }: any) => <CaseResult params={params} /> }));
  expect(has(tree, 'deferred')).toBe(true);
  expect(has(tree, 'responsibility')).toBe(false);
  expect(texts(tree)).toContain(DISCLAIMER);
});

test('결과: 불러오기에 실패해도 고정 안내는 보인다', async () => {
  serve(() => [500, { code: 'INTERNAL_ERROR', message: 'x' }]);
  const tree = await render(stack('CaseResult', { caseId: 1 }, { CaseResult: ({ params }: any) => <CaseResult params={params} /> }));
  expect(has(tree, 'error')).toBe(true);
  expect(texts(tree)).toContain(DISCLAIMER);
});

test('질문 화면: 답할 질문이 오면 입력창, 실패면 다시 시도, 안전 전환이면 안전 화면', async () => {
  let status = 'FAILED';
  const calls = serve((m, p) => {
    if (p === '/cases/1/questions') return [200, { status, failure: status === 'FAILED' ? { code: 'LLM_TIMEOUT', step: 'QUESTION' } : null, turns: [{ seq: 1, topic: 'T', question: '언제였나요?', answer: null, answer_unknown: false, answered: false }], pending_seq: status === 'QUESTIONING' ? 1 : null, can_skip: true, disclaimer: DISCLAIMER }];
    if (p === '/cases/1/retry') { status = 'QUESTIONING'; return [200, { status }]; }
    return [200, {}];
  });
  const tree = await render(stack('CaseQuestions', { caseId: 1 }, { CaseQuestions: ({ params }: any) => <CaseQuestions params={params} /> }));
  expect(has(tree, 'q-failed')).toBe(true);
  expect(texts(tree)).toContain('LLM_TIMEOUT');
  expect(calls).not.toContain('GET /cases/1');
  await press(tree, 'q-retry');
  expect(calls).toContain('POST /cases/1/retry');
  expect(has(tree, 'q-input')).toBe(true);
  expect(has(tree, 'q-waiting')).toBe(false);
  expect(has(tree, 'q-unknown')).toBe(true);
});

test('공개 신청: 동의 없이는 시작할 수 없고, 422 사유를 쉬운 문구로 보여 준다', async () => {
  let granted = false;
  const calls = serve((m, p, body) => {
    if (p === '/cases/consents' && m === 'GET') return [200, [cstate('CASE_PUBLIC', granted)]];
    if (p === '/cases/consents') { granted = true; return [200, cstate('CASE_PUBLIC', true)]; }
    if (p === '/cases/1/public') return [404, { code: 'CONTENT_NOT_FOUND', message: 'x' }];
    if (p === '/cases/1/publish') return [201, { id: 9, case_id: 1, status: 'DRAFT', summary: '3반 친구와 강남역 카페에서 싸웠어요 그리고 오래 이야기했어요', content_version: 1 }];
    if (p === '/public-cases/9' && m === 'PATCH')
      return [422, { code: 'PUBLIC_SUMMARY_UNSAFE', message: 'x', reasons: ['PLACE', 'CLASS'] }];
    if (p === '/public-cases/9/submit') return [200, { id: 9, case_id: 1, status: 'PENDING', summary: body && 's', content_version: 1 }];
    return [200, {}];
  });
  const tree = await render(stack('CasePublish', { caseId: 1 }, { CasePublish: ({ params }: any) => <CasePublish params={params} /> }));
  expect(tree.root.findByProps({ testID: 'publish-start' }).props.disabled).toBe(true);
  expect(texts(tree)).toContain('고지문 버전 draft-1');
  await press(tree, 'consent-public-check');
  await press(tree, 'publish-start');
  expect(calls).toContain('POST /cases/consents');
  expect(calls).toContain('POST /cases/1/publish');
  expect(has(tree, 'summary-input')).toBe(true);
  expect(tree.root.findByProps({ testID: 'summary-submit' }).props.disabled).toBe(false);
  await change(tree, 'summary-input', '3반 친구와 강남역 카페에서 싸웠어요 그리고 오래 이야기했어요!');
  expect(tree.root.findByProps({ testID: 'summary-submit' }).props.disabled).toBe(true); // 저장 먼저
  await press(tree, 'summary-save');
  const t = texts(tree);
  expect(t).toContain('장소');
  expect(t).toContain('반·기수');
});

test('공개 신청: 제출은 저장된 content_version 으로 보내고 PENDING 안내가 보인다', async () => {
  const sent: any[] = [];
  let granted = false;
  serve((m, p, body) => {
    if (p === '/cases/consents' && m === 'GET') return [200, [cstate('CASE_PUBLIC', granted)]];
    if (p === '/cases/consents') { granted = true; return [200, cstate('CASE_PUBLIC', true)]; }
    if (p === '/cases/1/public') return [404, { code: 'CONTENT_NOT_FOUND', message: 'x' }];
    if (p === '/cases/1/publish') return [201, { id: 9, case_id: 1, status: 'DRAFT', summary: '요약 요약 요약 요약 요약 요약 요약 요약 요약', content_version: 4 }];
    if (p === '/public-cases/9/submit') { sent.push(body); return [200, { id: 9, case_id: 1, status: 'PENDING', summary: 's', content_version: 4 }]; }
    return [200, {}];
  });
  const tree = await render(stack('CasePublish', { caseId: 1 }, { CasePublish: ({ params }: any) => <CasePublish params={params} /> }));
  await press(tree, 'consent-public-check');
  await press(tree, 'publish-start');
  await press(tree, 'summary-submit');
  expect(sent).toEqual([{ content_version: 4 }]);
  expect(texts(tree)).toContain('운영팀이 검토하고 있어요');
});

const detail = (over: object) => ({
  id: 5, status: 'PUBLISHED', summary: '공개 요약이에요', is_mine: false, closed: false, my_vote: null, can_vote: true,
  vote_options: [{ choice: 'A_MORE', label: 'A가 더' }, { choice: 'B_MORE', label: 'B가 더' }, { choice: 'BOTH', label: '둘 다' }, { choice: 'UNSURE', label: '판단하기 어려워요' }],
  result: { visible: false, final: false, min_sample: 10, options: [] }, ai_result: null, disclaimer: DISCLAIMER, ...over,
});

test('투표 상세: 표본 부족이면 결과 숨김 + AI 결과 없음, 투표하면 AI 결과가 열린다', async () => {
  serve((m, p) => {
    if (p === '/public-cases/5/votes') return [201, detail({ can_vote: false, my_vote: 'A_MORE', ai_result: { result: 'SCORED', responsibility_a: 30, responsibility_b: 70, limits: '고정 한계 문구', disclaimer: DISCLAIMER, note: '비교 불가' } })];
    return [200, detail({})];
  });
  const tree = await render(stack('PublicDetail', { id: 5 }, { PublicDetail: ({ params }: any) => <PublicDetail params={params} /> }));
  expect(texts(tree)).toContain('10명 이상 참여하면 공개돼요');
  expect(has(tree, 'vote-bars')).toBe(false);
  expect(has(tree, 'ai-result')).toBe(false);
  expect(texts(tree)).toContain(DISCLAIMER);
  await press(tree, 'vote-A_MORE');
  await press(tree, 'vote-submit');
  expect(has(tree, 'ai-result')).toBe(true);
  expect(texts(tree)).toContain('책임 비율 A 30% · B 70%');
  expect(texts(tree)).toContain('고정 한계 문구');
  expect(has(tree, 'vote-box')).toBe(false);
});

test('투표 상세: 표본이 충분하면 막대를 보여 준다', async () => {
  serve(() => [200, detail({ can_vote: false, my_vote: 'BOTH', result: { visible: true, final: false, min_sample: 10, options: [{ choice: 'A_MORE', percent: 55 }, { choice: 'B_MORE', percent: 45 }] } })]);
  const tree = await render(stack('PublicDetail', { id: 5 }, { PublicDetail: ({ params }: any) => <PublicDetail params={params} /> }));
  expect(has(tree, 'vote-bars')).toBe(true);
  expect(has(tree, 'vote-hidden')).toBe(false);
  expect(texts(tree)).toContain('A가 더 55%');
});

test('투표: 이미 투표했다는 오류는 쉬운 문구로', async () => {
  serve((m, p) => (p === '/public-cases/5/votes' ? [409, { code: 'ALREADY_VOTED', message: 'x' }] : [200, detail({})]));
  const tree = await render(stack('PublicDetail', { id: 5 }, { PublicDetail: ({ params }: any) => <PublicDetail params={params} /> }));
  await press(tree, 'vote-BOTH');
  await press(tree, 'vote-submit');
  expect(texts(tree)).toContain('이미 투표했어요.');
});

test('공개 신청: 이미 만든 초안이 있으면 불러와 이어서 고치고, 동의는 다시 묻지 않는다', async () => {
  const calls = serve((m, p) => {
    if (p === '/cases/consents') return [200, [cstate('CASE_PUBLIC', true)]];
    if (p === '/cases/1/public') return [200, { id: 9, case_id: 1, status: 'DRAFT', summary: '이어서 고칠 초안 요약이에요', content_version: 2 }];
    return [200, {}];
  });
  const tree = await render(stack('CasePublish', { caseId: 1 }, { CasePublish: ({ params }: any) => <CasePublish params={params} /> }));
  expect(calls).toContain('GET /cases/1/public');
  expect(tree.root.findByProps({ testID: 'summary-input' }).props.value).toBe('이어서 고칠 초안 요약이에요');
  expect(has(tree, 'consent-public-check')).toBe(false);
});

test('사연 작성: 서버 고지문과 버전이 보이고, 체크 뒤에 현재 버전으로 동의를 기록한 다음 접수한다', async () => {
  const calls: any[] = [];
  serve((m, p, body) => {
    if (p === '/cases/consents' && m === 'GET') return [200, [cstate('CASE_AI_PROCESSING', false), cstate('CASE_PUBLIC', false)]];
    if (p === '/cases/consents') { calls.push(body); return [200, cstate('CASE_AI_PROCESSING', true)]; }
    if (p === '/cases') return [201, { id: 3, status: 'RECEIVED', title: 't', created_at: '', disclaimer: '' }];
    return [200, {}];
  });
  const { CaseWrite } = require('../src/screens/cases/CaseWrite');
  const tree = await render(stack('CaseWrite', {}, { CaseWrite: () => <CaseWrite />, CaseQuestions: () => null }));
  const t = texts(tree);
  expect(t).toContain('고지문 버전 draft-1');
  expect(t).toContain('Anthropic(Claude API) — 처리 위탁·국외 이전');
  expect(t).toContain('<확정 필요>');
  expect(t).not.toContain('학습에 쓰지 않');
  await change(tree, 'f-title', '제목');
  await change(tree, 'f-event', '내용');
  expect(tree.root.findByProps({ testID: 'case-submit' }).props.disabled).toBe(true);
  await press(tree, 'consent-ai-check');
  await press(tree, 'case-submit');
  expect(calls).toEqual([{ kind: 'CASE_AI_PROCESSING', version: 'draft-1' }]);
});

test('사연 작성: 철회 뒤에는 접수 버튼을 눌러도 자동으로 동의하지 않는다', async () => {
  let agreed = true;
  const log: string[] = [];
  serve((m, p) => {
    log.push(`${m} ${p}`);
    if (p === '/cases/consents' && m === 'GET') return [200, [cstate('CASE_AI_PROCESSING', agreed)]];
    if (p === '/cases/consents/CASE_AI_PROCESSING') { agreed = false; return [204, null]; }
    return [200, {}];
  });
  const { CaseWrite } = require('../src/screens/cases/CaseWrite');
  const tree = await render(stack('CaseWrite', {}, { CaseWrite: () => <CaseWrite /> }));
  await change(tree, 'f-title', '제목');
  await change(tree, 'f-event', '내용');
  expect(tree.root.findByProps({ testID: 'case-submit' }).props.disabled).toBe(false);
  await press(tree, 'consent-ai-withdraw');
  expect(has(tree, 'consent-ai-check')).toBe(true);
  expect(tree.root.findByProps({ testID: 'case-submit' }).props.disabled).toBe(true);
  await press(tree, 'case-submit'); // 비활성이어도 강제로 눌러 본다
  expect(log.filter(l => l.startsWith('POST'))).toEqual([]);
});

test('공개 신청: 철회된 초안에서 "요약 다시 만들기"는 다시 체크해야만 동의를 기록한다', async () => {
  let granted = false;
  const log: string[] = [];
  serve((m, p) => {
    log.push(`${m} ${p}`);
    if (p === '/cases/consents' && m === 'GET') return [200, [cstate('CASE_PUBLIC', granted)]];
    if (p === '/cases/consents') { granted = true; return [200, cstate('CASE_PUBLIC', true)]; }
    if (p === '/cases/1/public') return [200, { id: 9, case_id: 1, status: 'WITHDRAWN', summary: '철회된 요약이에요 철회된 요약이에요', content_version: 3 }];
    if (p === '/cases/1/publish') return [201, { id: 9, case_id: 1, status: 'DRAFT', summary: '새 요약이에요 새 요약이에요 새 요약', content_version: 4 }];
    return [200, {}];
  });
  const tree = await render(stack('CasePublish', { caseId: 1 }, { CasePublish: ({ params }: any) => <CasePublish params={params} /> }));
  await press(tree, 'publish-again');
  expect(log.filter(l => l.startsWith('POST'))).toEqual([]);
  await press(tree, 'consent-public-check');
  await press(tree, 'publish-again');
  expect(log.filter(l => l.startsWith('POST'))).toEqual(['POST /cases/consents', 'POST /cases/1/publish']);
});

test('공개 신청: 사연만 내리기와 공개 동의 철회는 서로 다른 버튼이다', async () => {
  const log: string[] = [];
  serve((m, p) => {
    log.push(`${m} ${p}`);
    if (p === '/cases/consents' && m === 'GET') return [200, [cstate('CASE_PUBLIC', true)]];
    if (p === '/cases/1/public') return [200, { id: 9, case_id: 1, status: 'PUBLISHED', summary: '공개된 요약이에요 공개된 요약이에요', content_version: 3 }];
    return [200, {}];
  });
  const tree = await render(stack('CasePublish', { caseId: 1 }, { CasePublish: ({ params }: any) => <CasePublish params={params} /> }));
  expect(texts(tree)).toContain('이 사연만 내리기');
  expect(texts(tree)).toContain('공개 동의 철회 (공개된 내 사연이 모두 내려가요)');
  expect(texts(tree)).toContain('이름은 표시되지 않지만 사건 내용으로 알아볼 수 있어요');
  await press(tree, 'consent-public-withdraw');
  expect(log).toContain('DELETE /cases/consents/CASE_PUBLIC');
  expect(log).not.toContain('POST /public-cases/9/withdraw');
});

test('공개 신청: 안전 전환된 사연이면 요약을 비우고 안전 화면으로 간다', async () => {
  serve((m, p) => {
    if (p === '/cases/consents') return [200, [cstate('CASE_PUBLIC', true)]];
    if (p === '/cases/1/public') return [409, { code: 'CASE_SAFETY_LOCKED', message: 'x' }];
    return [200, {}];
  });
  const tree = await render(stack('CasePublish', { caseId: 1 }, {
    CasePublish: ({ params }: any) => <CasePublish params={params} />, CaseSafety: () => <Text testID="safety-screen">안전</Text>,
  }));
  expect(has(tree, 'safety-screen')).toBe(true);
  expect(has(tree, 'summary-input')).toBe(false);
});

test('동의 관리: 두 동의의 상태·고지문이 보이고 철회할 수 있다', async () => {
  const log: string[] = [];
  serve((m, p) => {
    log.push(`${m} ${p}`);
    if (p === '/cases/consents' && m === 'GET') return [200, [cstate('CASE_AI_PROCESSING', true), cstate('CASE_PUBLIC', false, 'old-0')]];
    if (p === '/cases') return [200, []];
    return [204, null];
  });
  const { CaseHome } = require('../src/screens/cases/CaseHome');
  const tree = await render(stack('CaseHome', {}, { CaseHome: () => <CaseHome /> }));
  await press(tree, 'consent-manage');
  expect(texts(tree)).toContain('동의함');
  expect(texts(tree)).toContain('고지문이 바뀌어 다시 동의가 필요해요');
  await press(tree, 'cm-notice-CASE_AI_PROCESSING');
  expect(has(tree, 'notice-CASE_AI_PROCESSING')).toBe(true);
  await press(tree, 'cm-withdraw-CASE_AI_PROCESSING');
  expect(log).toContain('DELETE /cases/consents/CASE_AI_PROCESSING');
});

test('투표 상세: 글이 없어지면(404) 요약을 지우고 목록으로 돌아간다', async () => {
  let pushed = false;
  const Host = () => {
    const nav = require('../src/nav/Stack').useNav();
    require('react').useEffect(() => { if (!pushed) { pushed = true; nav.push('PublicDetail', { id: 5 }); } }, [nav]);
    return <Text testID="list-screen">목록</Text>;
  };
  serve(() => [404, { code: 'CONTENT_NOT_FOUND', message: 'x' }]);
  const tree = await render(stack('Host', {}, { Host: () => <Host />, PublicDetail: ({ params }: any) => <PublicDetail params={params} /> }));
  expect(has(tree, 'list-screen')).toBe(true);
  expect(has(tree, 'pub-summary')).toBe(false);
});

test('신고: 사유 목록 창에서 고르면 신고가 접수된다', async () => {
  const log: any[] = [];
  serve((m, p, body) => {
    if (p === '/public-cases/5/report') { log.push(body); return [201, {}]; }
    return [200, detail({})];
  });
  const tree = await render(stack('PublicDetail', { id: 5 }, { PublicDetail: ({ params }: any) => <PublicDetail params={params} /> }));
  await press(tree, 'pub-report');
  expect(has(tree, 'report-modal')).toBe(true);
  await press(tree, 'report-ABUSE');
  expect(log).toEqual([{ reason: 'ABUSE' }]);
});

test('코칭: 안전 전환되면 플랜을 비우고 안전 화면으로 간다', async () => {
  const { CaseCoaching } = require('../src/screens/cases/CaseCoaching');
  serve(() => [409, { code: 'CASE_SAFETY_LOCKED', message: 'x' }]);
  const tree = await render(stack('CaseCoaching', { caseId: 1 }, {
    CaseCoaching: ({ params }: any) => <CaseCoaching params={params} />, CaseSafety: () => <Text testID="safety-screen">안전</Text>,
  }));
  expect(has(tree, 'safety-screen')).toBe(true);
});

test('답 보내기: 같은 버튼을 연속으로 눌러도 한 번만 보낸다', async () => {
  let posts = 0;
  serve((m, p) => {
    if (p === '/cases/1/questions') return [200, { status: 'QUESTIONING', turns: [{ seq: 1, topic: 'T', question: '언제?', answer: null, answer_unknown: false, answered: false }], pending_seq: 1, can_skip: false, disclaimer: DISCLAIMER }];
    if (p === '/cases/1/turns/1') { posts++; return [200, { status: 'QUESTIONING', turn: {} }]; }
    return [200, {}];
  });
  const tree = await render(stack('CaseQuestions', { caseId: 1 }, { CaseQuestions: ({ params }: any) => <CaseQuestions params={params} /> }));
  await change(tree, 'q-input', '어제요');
  await act(async () => { const b = tree.root.findByProps({ testID: 'q-send' }).props.onPress; b(); b(); });
  await act(async () => {});
  expect(posts).toBe(1);
});
