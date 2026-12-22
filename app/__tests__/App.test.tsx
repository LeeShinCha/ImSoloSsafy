/**
 * 화면 흐름 테스트: 가짜 서버 응답으로 가입 → 참여 준비 → 추천 → 매칭 → 연락 수단까지.
 *
 * @format
 */

import ReactTestRenderer from 'react-test-renderer';
import { launchImageLibrary } from 'react-native-image-picker';

import App from '../App';
import { ERROR_MESSAGES } from '../src/api/errors';
import { tokens } from '../src/api/tokens';

type Reply = { status?: number; body?: unknown };
type Sent = { method: string; path: string; body: any };

jest.setTimeout(30_000); // 첫 테스트는 화면 코드를 모두 읽느라 느리다

let server: Record<string, (body: any) => Reply>;
let sent: Sent[];
let tree: ReactTestRenderer.ReactTestRenderer;

const last = (method: string, path: string) => sent.filter(s => s.method === method && s.path === path).pop();

beforeEach(async () => {
  jest.useFakeTimers();
  sent = [];
  server = {
    'POST /stats/heartbeat': () => ({ body: { active: null } }),
    'GET /assessments/love-language/me': () => ({ body: [] }),
    'GET /stats/overview': () => ({ body: STATS }),
    'GET /assessments/values/me': () => ({
      body: { answers: [], total: 2, value_type: null, value_type_label: null },
    }),
    'GET /me/consents': () => ({ body: [] }),
  };
  await tokens.clear();
  globalThis.fetch = jest.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const req = input instanceof Request ? input : new Request(String(input), init);
    const path = new URL(req.url).pathname.replace('/api/v1', '');
    const text = await req.text();
    const body = text.startsWith('{') ? JSON.parse(text) : text;
    sent.push({ method: req.method, path, body });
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

const STATS = {
  participants_total: null,
  active_now: { LOVE_LANGUAGE: null, VALUE: null, DAILY: null },
  love_language: { ALL: null, MALE: null, FEMALE: null },
  my_type: null,
  same_type_ratio: null,
  my_type_genders: null,
  min_sample: 10,
};
const SETTINGS = {
  mode: 'TEST_ONLY',
  paused: false,
  want_genders: ['FEMALE'],
  age_min: null,
  age_max: null,
  match_campuses: [],
  exclude_same_class: true,
  opted_in_at: null,
  missing: [] as string[],
};
const PERSON = {
  user_id: '00000000-0000-4000-8000-000000000002',
  name: '김가상',
  age: 26,
  bio: '산책 좋아해요',
  photos: [{ url: '/api/v1/photos/m', thumb_url: '/api/v1/photos/t' }],
  traits: [{ label: '흡연', value: '비흡연' }],
  mbti: null,
  height_cm: null,
  religion: null,
  sns_handle: null,
  date_styles: ['WALK'],
  hashtags: [],
  love_language_type: 'WORDS',
  love_language_label: '인정하는 말',
  interests: ['등산'],
  campus: 'GUMI',
};
const CARD = {
  ...PERSON,
  value_match_rate: 80,
  reasons: ['같은 취미: 등산'],
  score: 0.9,
};
const feed = (items: unknown[], empty: string | null = null) => ({
  items,
  next_cursor: null,
  empty_reason: empty,
});

async function settle() {
  for (let i = 0; i < 10; i++) {
    await ReactTestRenderer.act(async () => {
      await Promise.resolve();
    });
  }
}
async function open(signedIn = true) {
  if (signedIn) {
    await tokens.set({ access: 'a', refresh: 'r' });
  }
  await ReactTestRenderer.act(async () => {
    tree = ReactTestRenderer.create(<App />);
  });
  await settle();
  if (signedIn) {
    await press('테스트');
  }
}
const find = (label: string, prop: string) =>
  tree.root.findAll(n => n.props.accessibilityLabel === label && typeof n.props[prop] === 'function');
function control(label: string, prop: string) {
  const hit = tree.root.findAll(
    n => n.props.accessibilityLabel === label && typeof n.props[prop] === 'function',
  )[0];
  if (!hit) {
    throw new Error(`'${label}' 없음. 화면: ${screen()}`);
  }
  return hit;
}
async function press(label: string) {
  const target = control(label, 'onPress');
  if (target.props.disabled) {
    throw new Error(`'${label}' 버튼이 꺼져 있음`);
  }
  await ReactTestRenderer.act(async () => target.props.onPress());
  await settle();
}
async function type(label: string, text: string) {
  await ReactTestRenderer.act(async () => control(label, 'onChangeText').props.onChangeText(text));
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

test('처음 온 사람은 코드 확인 뒤 가입 정보와 필수 동의 3개를 내야 들어간다', async () => {
  server['POST /auth/otp'] = () => ({ status: 202, body: { message: '' } });
  server['POST /auth/verify'] = body =>
    body.signup
      ? {
          body: {
            access: 'a',
            refresh: 'r',
            expires_in: 1800,
            is_new_user: true,
          },
        }
      : { status: 409, body: { code: 'SIGNUP_REQUIRED', message: '' } };
  await open(false);
  await type('이메일', 'fake@example.com');
  await press('인증 코드 받기');
  await type('인증 코드', '123456');
  await press('확인');
  await type('이름', '홍가상');
  await press('서울');
  await type('반', '1');
  await type('기수', '13');
  await press('남성');
  await type('태어난 해', '2000');
  await press('이용약관에 동의해요');
  await press('개인정보 처리방침에 동의해요');
  await expect(press('가입하기')).rejects.toThrow('꺼져 있음');
  await press('커뮤니티 운영정책에 동의해요');
  await press('가입하기');
  await press('테스트');
  expect(last('POST', '/auth/verify')?.body).toEqual({
    email: 'fake@example.com',
    code: '123456',
    signup: {
      real_name: '홍가상',
      campus: 'SEOUL',
      class_group: '1',
      generation: 13,
      gender: 'MALE',
      birth_year: 2000,
      terms_agreed: true,
      privacy_agreed: true,
      community_policy_agreed: true,
    },
  });
  expect(screen()).toContain('사랑의 언어');
  expect(await tokens.get()).toEqual({ access: 'a', refresh: 'r' });
});

test('사랑의 언어: 답을 골라야 넘어가고 결과에 공동 대표 유형과 분포 숨김이 보인다', async () => {
  const questions = [1, 2].map(id => ({
    id,
    code: `LL${id}`,
    version: 1,
    category: null,
    body: `문항 ${id}`,
    options: [
      { index: 0, label: '보기 가' },
      { index: 1, label: '보기 나' },
    ],
  }));
  const result = {
    perspective: 'RECEIVE',
    primary_type: 'WORDS',
    primary_label: '인정하는 말',
    primary_types: ['WORDS', 'GIFTS'],
    primary_labels: ['인정하는 말', '선물'],
    scores: {},
    ratios: { words: 50, gifts: 50, service: 0, touch: 0, quality_time: 0 },
    question_version: 1,
  };
  server['GET /assessments/love-language/questions'] = () => ({
    body: questions,
  });
  server['POST /assessments/love-language'] = () => {
    server['GET /assessments/love-language/me'] = () => ({ body: [result] });
    return { body: { ...result, participants_today: null } };
  };
  await open();
  await press('시작하기');
  await expect(press('다음')).rejects.toThrow('꺼져 있음');
  await press('보기 나');
  await press('다음');
  await press('보기 가');
  await press('결과 보기');
  expect(last('POST', '/assessments/love-language')?.body).toEqual({
    perspective: 'RECEIVE',
    answers: [
      { question_id: 1, choice: 1 },
      { question_id: 2, choice: 0 },
    ],
  });
  expect(screen()).toContain('다정한 응원단장');
  expect(screen()).toContain('함께하는 시간, 선물 유형과도 잘 어울려요');
  expect(screen()).toContain('대표 유형이 두 개예요');
  expect(screen()).not.toContain('words');
  expect(screen()).toContain('10명 이상 참여하면');
  expect(screen()).toContain('연애 성공률이 아닙니다');
  const beats = sent.filter(s => s.path === '/stats/heartbeat');
  expect(beats.length).toBe(1);
  expect(Object.keys(beats[0].body).sort()).toEqual(['session', 'test_kind']);
});

test('연애 캐릭터: 결과에 내 캐릭터가 보이고 도감에서 20종과 잘 맞는 캐릭터로 이동한다', async () => {
  server['GET /assessments/love-language/me'] = () => ({
    body: [
      {
        perspective: 'RECEIVE',
        primary_type: 'WORDS',
        primary_label: '인정하는 말',
        primary_types: ['WORDS'],
        primary_labels: ['인정하는 말'],
        scores: {},
        ratios: { words: 60, quality_time: 40, gifts: 0, service: 0, touch: 0 },
        question_version: 1,
        character: 'M01',
        character_name: '리디 재질 집착광공',
      },
    ],
  });
  server['GET /stats/overview'] = () => ({
    body: { ...STATS, same_character_ratio: 12.5 },
  });
  await open();
  expect(screen()).toContain('연애 캐릭터는 리디 재질 집착광공이에요');
  await press('결과 보기');
  expect(screen()).toContain('나의 연애 캐릭터');
  expect(screen()).toContain('#말 #시간');
  expect(screen()).toContain('같은 캐릭터 조합(남·여 합산)은 12.5%');
  await press('데이트 브이로그 감독'); // 잘 맞는 캐릭터
  expect(screen()).toContain('길모퉁이 빛 한 줄기');
  await press('뒤로');
  await press('연애 캐릭터 도감, 20종');
  const cells = tree.root.findAll(
    n => n.props.accessibilityRole === 'button' && typeof n.props.onPress === 'function',
  );
  expect(new Set(cells.map(n => n.props.accessibilityLabel).filter(l => l !== '뒤로')).size).toBe(20);
  await press('여자 캐릭터');
  expect(screen()).not.toContain('그냥 돼공');
  await press('커플티 우연 호소인');
  expect(screen()).toContain('#스킨십 #선물');
  expect(screen()).toContain('연애 성공률이 아닙니다');
  await press('뒤로'); // 상세 → 도감
  expect(screen()).toContain('연애 캐릭터 도감');
});

test('연애 캐릭터 도감은 테스트 전에도 테스트 탭에서 바로 볼 수 있다', async () => {
  await open();
  await press('연애 캐릭터 도감, 20종');
  expect(screen()).toContain('직진 골든리트리버');
  await press('뒤로');
  expect(screen()).toContain('어떤 방식으로 사랑받고 싶은지');
});

test('표현하는 방식: 같은 문항을 주는 입장으로 묻는다', async () => {
  server['GET /assessments/love-language/me'] = () => ({
    body: [
      {
        perspective: 'RECEIVE',
        primary_types: ['WORDS'],
        ratios: { words: 100 },
      },
    ],
  });
  server['GET /assessments/love-language/questions'] = () => ({
    body: [
      {
        id: 1,
        body: '연인에게 더 듣고 싶은 것은?',
        options: [{ index: 0, label: '고맙다는 말' }],
      },
    ],
  });
  await open();
  await press('표현하는 방식도 알아보기');
  expect(screen()).toContain('어떻게 마음을 표현할까요?');
  expect(screen()).not.toContain('듣고 싶은 것은');
});

test('참여 준비: 부족한 항목을 할 일로 보여 주고, 다 되면 시작할 수 있다', async () => {
  let missing = ['DATING_ADULT_CONSENT', 'TRAIT_SMOKING', 'TRAIT_DRINKING', 'PHOTO_REVIEW'];
  server['GET /recommendations'] = () => ({ body: feed([], 'NOT_JOINED') });
  server['GET /me/match-settings'] = () => ({ body: { ...SETTINGS, missing } });
  server['POST /me/consents'] = () => {
    missing = [];
    return { body: [] };
  };
  server['PUT /me/match-settings'] = () => ({
    body: { ...SETTINGS, mode: 'MATCHING' },
  });
  await open();
  await press('추천');
  await press('참여 준비하기');
  expect(screen().match(/흡연·음주 알려 주기/g)).toHaveLength(1); // 두 항목이지만 할 일은 하나
  expect(screen()).toContain('운영자가 사진을 확인하고 있어요');
  await expect(press('참여 시작')).rejects.toThrow('꺼져 있음');
  await press('동의하고 계속');
  expect(last('POST', '/me/consents')?.body).toEqual({ kind: 'DATING_ADULT' });
  await press('참여 시작');
  expect(last('PUT', '/me/match-settings')?.body).toMatchObject({
    mode: 'MATCHING',
    want_genders: ['FEMALE'],
  });
});

test('추천 카드 → 관심 → 매칭 → 동의해야 연락 수단 공유', async () => {
  const detail = {
    match_id: 7,
    source: 'LIKE',
    created_at: '2026-12-01T00:00:00Z',
    partner: PERSON,
    my_contact: null as string | null,
    partner_contact: null,
  };
  server['GET /recommendations'] = () => ({ body: feed([CARD]) });
  server['POST /reactions'] = () => ({ body: { matched: true, match_id: 7 } });
  server['GET /matches/7'] = () => ({ body: detail });
  server['POST /matches/7/contact'] = body => ({
    body: { ...detail, my_contact: body.contact_note },
  });
  await open();
  await press('추천');
  for (const text of ['김가상, 26', '구미', '흡연 비흡연', '같은 취미: 등산', '가치관 일치율 80%']) {
    expect(screen()).toContain(text);
  }
  await press('관심 보내기');
  await press('매칭 보기');
  await type('오픈채팅 링크나 아이디', '카톡 solo');
  await expect(press('공유하기')).rejects.toThrow('꺼져 있음');
  await press('이 상대에게 공개하는 데 동의해요');
  await press('공유하기');
  expect(last('POST', '/matches/7/contact')?.body).toEqual({
    contact_note: '카톡 solo',
    agree: true,
  });
  expect(screen()).toContain('카톡 solo');
});

test('좋아요 한도면 카드를 남기고, 이미 떠난 사람이면 다음으로 넘어간다', async () => {
  server['GET /recommendations'] = () => ({
    body: feed([CARD, { ...CARD, user_id: 'x', name: '이가상' }]),
  });
  server['POST /reactions'] = () => ({
    status: 429,
    body: { code: 'LIKE_LIMIT', message: '' },
  });
  await open();
  await press('추천');
  await press('관심 보내기');
  expect(screen()).toContain(ERROR_MESSAGES.LIKE_LIMIT);
  expect(screen()).toContain('김가상');
  server['POST /reactions'] = () => ({
    status: 404,
    body: { code: 'USER_NOT_FOUND', message: '' },
  });
  await press('관심 보내기');
  expect(screen()).toContain('이가상');
});

test('원하는 특성: 특성마다 5단계·원하는 값 하나·여러 개로 고르고, 값별 단계로 바꿔 보낸다', async () => {
  const trait = (code: string, label: string, options: [string, string][]) => ({
    code,
    label,
    group_code: 'LIFESTYLE',
    options: options.map(([c, l]) => ({ code: c, label: l })),
    is_public: true,
    is_required: false,
    needs_consent: null,
  });
  server['GET /me/sanctions'] = () => ({ body: [] });
  server['GET /me/match-settings'] = () => ({ body: SETTINGS });
  server['GET /traits'] = () => ({
    body: [
      trait('SMOKING', '흡연', [
        ['NON', '비흡연'],
        ['SOMETIMES', '가끔'],
        ['YES', '흡연'],
      ]),
      trait('DATE_FREQ', '데이트 빈도', [
        ['WEEKLY_4PLUS', '주 4회 이상'],
        ['WEEKLY_2_3', '주 2~3회'],
        ['WEEKLY', '주 1회'],
        ['BIWEEKLY', '2주에 1회'],
      ]),
      trait('RELIGION', '종교', [
        ['NONE', '무교'],
        ['CHRISTIAN', '개신교'],
        ['CATHOLIC', '천주교'],
        ['BUDDHIST', '불교'],
        ['OTHER', '기타'],
      ]),
    ],
  });
  server['GET /me/preferences'] = () => ({
    body: [
      { factor: 'SMOKING', value_code: 'SOMETIMES', level: 'DISLIKE' },
      { factor: 'SMOKING', value_code: 'YES', level: 'DISLIKE' },
      { factor: 'SMOKING', value_code: 'NON', level: 'PREFER' },
    ],
  });
  server['PUT /me/preferences'] = () => ({ body: [] });
  await open();
  await press('내 정보');
  await press('이상형');
  expect(screen()).toContain('같은 반 사람은 서로 안 보이게 하기'); // 첫 탭은 만나고 싶은 사람
  await press('원하는 특성');
  expect(screen()).toContain('비선호'); // 저장된 흡연 단계
  expect(screen()).not.toContain('가끔'); // 값별로 묻지 않는다
  await press('흡연: 제외');
  expect(screen()).toContain('제외를 1개 골랐어요');
  await press('주 1회');
  await press('불교');
  await press('천주교');
  await press('저장');
  expect(last('PUT', '/me/preferences')?.body).toEqual({
    items: [
      { factor: 'SMOKING', value_code: 'SOMETIMES', level: 'EXCLUDE' },
      { factor: 'SMOKING', value_code: 'YES', level: 'EXCLUDE' },
      { factor: 'SMOKING', value_code: 'NON', level: 'PREFER' },
      { factor: 'DATE_FREQ', value_code: 'WEEKLY_4PLUS', level: 'DISLIKE' },
      { factor: 'DATE_FREQ', value_code: 'WEEKLY_2_3', level: 'NEUTRAL' },
      { factor: 'DATE_FREQ', value_code: 'WEEKLY', level: 'PREFER' },
      { factor: 'DATE_FREQ', value_code: 'BIWEEKLY', level: 'NEUTRAL' },
      { factor: 'RELIGION', value_code: 'NONE', level: 'DISLIKE' },
      { factor: 'RELIGION', value_code: 'CHRISTIAN', level: 'DISLIKE' },
      { factor: 'RELIGION', value_code: 'CATHOLIC', level: 'PREFER' },
      { factor: 'RELIGION', value_code: 'BUDDHIST', level: 'PREFER' },
      { factor: 'RELIGION', value_code: 'OTHER', level: 'DISLIKE' },
    ],
  });
  expect(last('PUT', '/me/match-settings')).toBeUndefined(); // 바꾸지 않은 탭은 보내지 않는다
});

test('이상형: 만나고 싶은 사람과 원하는 특성을 저장 한 번으로 함께 보낸다', async () => {
  server['GET /me/sanctions'] = () => ({ body: [] });
  server['GET /me/match-settings'] = () => ({ body: SETTINGS });
  server['GET /traits'] = () => ({ body: [] });
  server['GET /me/preferences'] = () => ({ body: [] });
  server['PUT /me/match-settings'] = () => ({ body: SETTINGS });
  await open();
  await press('내 정보');
  expect(screen()).toMatch(/프로필.*내 특성.*이상형.*이상형 우선순위.*양보할 수 없는 가치관/); // 메뉴 순서
  expect(screen()).not.toContain('만나고 싶은 사람 포함');
  expect(find('사진', 'onPress')).toHaveLength(0); // 사진은 프로필 안으로
  expect(find('만나고 싶은 사람', 'onPress')).toHaveLength(0); // 이상형 안의 탭으로
  await press('이상형');
  await press('남성');
  await press('저장');
  expect(last('PUT', '/me/match-settings')?.body.want_genders).toEqual(['FEMALE', 'MALE']);
  expect(last('PUT', '/me/preferences')).toBeUndefined();
});

test('동의 관리: 철회하면 같은 자리에 다시 동의하기 버튼이 생긴다', async () => {
  let agreed = true;
  const list = () => [
    { kind: 'PHOTO_PROCESSING', required: false, agreed, needs_renewal: false },
    { kind: 'DATING_ADULT', required: false, agreed: false, needs_renewal: false },
  ];
  server['GET /me/sanctions'] = () => ({ body: [] });
  server['GET /me/match-settings'] = () => ({ body: SETTINGS });
  server['GET /me/consents'] = () => ({ body: list() });
  server['DELETE /me/consents/PHOTO_PROCESSING'] = () => {
    agreed = false;
    return { body: list() };
  };
  server['POST /me/consents'] = () => {
    agreed = true;
    return { body: list() };
  };
  await open();
  await press('내 정보');
  expect(screen()).toContain('동의 관리');
  expect(find('동의하기: 연애 매칭 참여 (성인)', 'onPress')).toHaveLength(1); // 안 한 동의도 여기서 할 수 있다
  await press('동의 철회: 사진 처리와 검수');
  expect(screen()).toContain('올린 사진이 모두 지워져요');
  await press('철회하기');
  await press('다시 동의하기: 사진 처리와 검수');
  expect(last('POST', '/me/consents')?.body).toEqual({ kind: 'PHOTO_PROCESSING' });
  expect(find('동의 철회: 사진 처리와 검수', 'onPress')).toHaveLength(1);
});

test('사진은 동의한 뒤에만 고를 수 있다', async () => {
  let agreed = false;
  server['GET /me/sanctions'] = () => ({ body: [] });
  server['GET /me/match-settings'] = () => ({ body: SETTINGS });
  server['GET /me/photos'] = () => ({ body: [] });
  server['GET /me/consents'] = () => ({
    body: agreed
      ? [
          {
            kind: 'PHOTO_PROCESSING',
            required: false,
            agreed: true,
            needs_renewal: false,
          },
        ]
      : [],
  });
  server['POST /me/consents'] = () => {
    agreed = true;
    return { body: [] };
  };
  server['GET /me/profile'] = () => ({
    status: 404,
    body: { code: 'PROFILE_NOT_FOUND', message: '' },
  });
  server['GET /interests'] = () => ({ body: [] });
  (launchImageLibrary as jest.Mock).mockResolvedValue({ didCancel: true });
  await open();
  await press('내 정보');
  await press('프로필, 사진 포함'); // 사진은 프로필 화면 안에서 올린다
  expect(find('사진 고르기', 'onPress')).toHaveLength(0);
  await press('동의하고 계속');
  await press('사진 고르기');
  expect(launchImageLibrary).toHaveBeenCalledTimes(1);
  expect(last('POST', '/me/photos')).toBeUndefined(); // 고르지 않고 닫으면 보내지 않는다
});

test('불러오기에 실패하면 이유와 다시 시도가 보인다', async () => {
  server['GET /matches'] = () => ({
    status: 500,
    body: { code: 'INTERNAL_ERROR', message: '' },
  });
  await open();
  await press('매칭');
  expect(screen()).toContain(ERROR_MESSAGES.INTERNAL_ERROR);
  server['GET /matches'] = () => ({ body: [] });
  await press('다시 시도');
  expect(screen()).toContain('아직 매칭이 없어요');
});

describe('가치관', () => {
  const question = (id: number) => ({
    id,
    code: `V0${id}`,
    version: 1,
    category: 'MONEY',
    category_label: '금전',
    body: `상황 ${id}`,
    options: [],
  });
  beforeEach(() => {
    server['GET /assessments/values/questions'] = () => ({
      body: [question(1), question(2)],
    });
    server['GET /assessments/values/me'] = () => ({
      body: {
        answers: [{ question_id: 1, is_ok: true }],
        total: 2,
        value_type: null,
        value_type_label: null,
      },
    });
    server['POST /assessments/values'] = () => ({
      body: {
        value_type: null,
        value_type_label: null,
        answered: 2,
        participants_today: null,
      },
    });
  });
  const checked = (label: string) =>
    tree.root
      .findAll(n => n.props.accessibilityLabel === label && typeof n.props.onPress === 'function')
      .map(n => n.props.accessibilityState.checked);

  test('전에 고른 답이 보이고 바꾼 답만 보낸다', async () => {
    await open();
    expect(screen()).toContain('2개 중 1개에 답했어요');
    await press('이어서 답하기');
    expect(screen()).toContain('금전');
    expect(screen()).not.toContain('MONEY');
    expect(checked('괜찮다')).toContain(true);
    await press('안 괜찮다'); // 첫 문항을 바꿨다가
    await press('괜찮다'); // 되돌리면 바뀐 답이 아니다
    await expect(press('바뀐 답이 없어요')).rejects.toThrow('꺼져 있음');
    await press('안 괜찮다');
    await press('1개 저장하기');
    expect(last('POST', '/assessments/values')?.body).toEqual({
      answers: [{ question_id: 1, is_ok: false }],
    });
    await press('확인');
    expect(sent.filter(s => s.method === 'POST' && s.path === '/assessments/values')).toHaveLength(1);
  });

  test('저장하지 않고 나가도 고른 답은 저장된다', async () => {
    await open();
    await press('이어서 답하기');
    await press('안 괜찮다');
    await press('뒤로');
    expect(last('POST', '/assessments/values')?.body).toEqual({
      answers: [{ question_id: 1, is_ok: false }],
    });
  });

  test('문항별 통계는 사람이 적으면 숨긴다', async () => {
    server['GET /stats/values'] = () => ({
      body: [
        {
          question_id: 1,
          segment: 'ALL',
          hidden: false,
          ok_rate: 0.625,
          total: 16,
        },
        {
          question_id: 2,
          segment: 'ALL',
          hidden: true,
          ok_rate: null,
          total: null,
        },
      ],
    });
    await open();
    await press('다른 사람들의 답 보기');
    expect(screen()).toContain('63%');
    expect(screen()).toContain('아직 답한 사람이 적어요');
  });
});

describe('선택 기능', () => {
  const choice = (more: object) => ({
    id: 7,
    body: '더 설레는 쪽은?',
    options: [
      { index: 0, label: '깜짝 데이트' },
      { index: 1, label: '완벽한 계획' },
    ],
    my_choice: null,
    choice_counts: null,
    ...more,
  });

  test('밸런스 게임: 고르면 저장되고, 사람이 충분할 때만 비율이 보인다', async () => {
    let counts: object | null = null;
    server['GET /balance-games'] = () => ({ body: [choice({})] });
    server['POST /balance-games/answer'] = body => ({
      body: choice({ my_choice: body.choice, choice_counts: counts }),
    });
    server['GET /recommendations'] = () => ({ body: feed([], 'NOT_JOINED') });
    await open();
    expect(find('밸런스 게임', 'onPress')).toHaveLength(0); // 테스트 탭에는 없다
    await press('추천');
    await press('밸런스 게임');
    await press('깜짝 데이트');
    expect(last('POST', '/balance-games/answer')?.body).toEqual({
      question_id: 7,
      choice: 0,
    });
    expect(screen()).toContain('더 모이면 비율이 보여요');
    counts = { 1: 12 };
    await press('완벽한 계획');
    expect(screen()).toContain('100%');
    expect(screen()).toContain('0%'); // 아무도 안 고른 보기도 보인다
  });

  test('오늘의 질문: 없으면 안내하고, 있으면 답한다', async () => {
    server['GET /daily-question'] = () => ({
      status: 404,
      body: { code: 'QUESTION_NOT_FOUND', message: '' },
    });
    server['GET /recommendations'] = () => ({ body: feed([], 'NOT_JOINED') });
    await open();
    expect(find('오늘의 질문', 'onPress')).toHaveLength(0); // 테스트 탭에는 없다
    await press('추천');
    await press('오늘의 질문');
    expect(screen()).toContain('오늘의 질문이 아직 없어요');
    await press('뒤로');
    const day = { publish_date: '2026-12-13', participants_today: null };
    server['GET /daily-question'] = () => ({ body: choice(day) });
    server['POST /daily-question/answer'] = body => ({
      body: choice({ ...day, my_choice: body.choice }),
    });
    await press('오늘의 질문');
    await press('완벽한 계획');
    expect(last('POST', '/daily-question/answer')?.body).toEqual({
      question_id: 7,
      choice: 1,
    });
    expect(screen()).toContain('한 번만 답할 수 있어요');
    await press('깜짝 데이트'); // 이미 답했으면 다시 보내지 않는다
    expect(sent.filter(c => c.method === 'POST' && c.path === '/daily-question/answer')).toHaveLength(1);
  });

  test('이상형 우선순위: 4개 순서를 바꿔 저장한다 (사랑의 언어 없음)', async () => {
    server['GET /me/sanctions'] = () => ({ body: [] });
    server['GET /me/match-settings'] = () => ({ body: SETTINGS });
    server['GET /me/priorities'] = () => ({ body: { factors: [] } });
    server['PUT /me/priorities'] = body => ({ body });
    await open();
    await press('내 정보');
    await press('이상형 우선순위');
    expect(screen()).toContain('가치관 (20문답 기준)');
    expect(screen()).not.toContain('사랑의 언어');
    await press('이상형 위로');
    await press('이 순서로 저장');
    expect(last('PUT', '/me/priorities')?.body).toEqual({
      factors: ['INTERESTS', 'IDEAL', 'LIFESTYLE', 'VALUES'],
    });
  });

  test('사용설명서: 내 유형 설명을 고치고 되돌린다', async () => {
    const manual = (more: object) => ({
      type_key: null,
      love_language_type: 'GIFTS',
      value_type: null,
      sections: [
        {
          section: 'DO',
          title: '이렇게 해 주세요',
          body: '기본',
          is_default: true,
          is_edited: false,
          ...more,
        },
      ],
    });
    server['GET /me/manual'] = () => ({ body: manual({}) });
    server['PUT /me/manual'] = body => ({
      body: manual(body.body ? { body: body.body, is_default: false, is_edited: true } : {}),
    });
    await open();
    await press('나의 연애 사용설명서');
    expect(screen()).toContain('편의점 간식이라도');
    await press('‘이렇게 해 주세요’ 고치기');
    await type('이렇게 해 주세요 내용', '꽃 한 송이면 충분해요');
    await press('저장');
    expect(last('PUT', '/me/manual')?.body).toEqual({
      section: 'DO',
      body: '꽃 한 송이면 충분해요',
    });
    expect(screen()).toContain('꽃 한 송이면 충분해요');
    await press('‘이렇게 해 주세요’ 원래 문구로');
    expect(screen()).toContain('편의점 간식이라도');
  });

  test('짝사랑 고르기는 없다: 추천과 매칭 화면에 버튼이 없다', async () => {
    server['GET /recommendations'] = () => ({ body: feed([CARD]) });
    server['GET /matches'] = () => ({ body: [] });
    await open();
    await press('추천');
    expect(screen()).not.toContain('짝사랑');
    expect(screen()).toContain('관심 보내기');
    await press('매칭');
    expect(screen()).not.toContain('짝사랑');
  });

  test('궁합 리포트: AI 설명이 준비 전이어도 공통점과 유형 궁합이 보인다', async () => {
    server['GET /matches'] = () => ({
      body: [
        {
          match_id: 5,
          source: 'LIKE',
          created_at: '2026-12-01T00:00:00Z',
          partner: {
            user_id: PERSON.user_id,
            name: PERSON.name,
            love_language_type: 'WORDS',
          },
        },
      ],
    });
    server['GET /matches/5'] = () => ({
      body: {
        match_id: 5,
        source: 'LIKE',
        created_at: '2026-12-01T00:00:00Z',
        partner: PERSON,
        my_contact: null,
        partner_contact: null,
      },
    });
    server['GET /matches/5/report'] = () => ({
      body: {
        match_id: 5,
        status: 'preparing',
        body: null,
        value_match_rate: 80,
        reasons: ['같은 취미: 등산'],
        my_love_type: 'GIFTS',
        partner_love_type: 'WORDS',
      },
    });
    await open();
    await press('매칭');
    await press('김가상, 12월 1일');
    await press('궁합 리포트 보기');
    expect(screen()).toContain('가치관 일치율 80%');
    expect(screen()).toContain('표현 방식이 잘 어울리는 편이에요');
    expect(screen()).toContain('아직 준비 중이에요');
  });
});
