// 구현점 3 (AI 연인 관계 분석) API. 응답 모양은 impl-3/backend/cases/api.py 의 스키마를 따른다.
// 합칠 때: 이 파일과 src/screens/cases, src/ui/poll.ts 를 팀 앱으로 옮기면 된다.
import { ApiError } from './client';
import { call, S } from './http';

export const DISCLAIMER = '법적 과실 판단이나 심리 진단이 아닙니다. 상대방의 직접 진술은 확인되지 않았습니다.';

export const LIMITS = { title: 100, event: 3000, own_view: 2000, partner_view: 2000, background: 2000, question: 500, answer: 500 };

export type CaseStatus =
  | 'RECEIVED' | 'QUESTIONING' | 'READY' | 'ANALYZING' | 'COMPLETED' | 'DEFERRED' | 'FAILED' | 'SAFETY_REDIRECT';

/** risk_numbers·risk_note: 위험 유형이 2가지 이상일 때 작성자 본인에게만 온다 (guidance 에도 같은 문장이 들어 있다). */
export type Safety = { guidance: string; contacts: { name: string; contact: string }[]; risk_numbers?: number[]; risk_note?: string | null };

/** 서버 failure: code·step 은 FAILED 일 때, message 는 SAFETY_UNCERTAIN(안전 확인을 못 마침)일 때 온다. */
export type Failure = { code: string; step: string | null; message?: string | null };
/** 안전 확인을 못 마쳐 분석을 멈춘 상태 (위험 판정이 아니다). */
export const SAFETY_UNCERTAIN = 'SAFETY_UNCERTAIN';
/** 끝난 사연의 안전 재검사가 모델 오류·거절로 끝났다. 화면은 SAFETY_UNCERTAIN 과 똑같이 다룬다. */
export const SAFETY_CHECK_ERROR = 'SAFETY_CHECK_ERROR';
export const isSafetyBlock = (code?: string | null) => code === SAFETY_UNCERTAIN || code === SAFETY_CHECK_ERROR;
/** 끝난 사연의 안전 재검사가 진행 중이면 'RUNNING' (결과는 아직 막혀 있다). */
export type SafetyCheck = 'RUNNING' | null;
/** 목록 전용: 'UNCERTAIN' 은 안전 확인을 못 마쳐 멈춘 사연 (상세는 failure·safety 로 알린다). */
export type ListSafetyCheck = SafetyCheck | 'UNCERTAIN';
export const UNCERTAIN_FALLBACK = '안전 확인을 마치지 못해 분석을 멈췄어요';

export type CaseMode = 'SOLO' | 'DUAL';
export type CaseSummary = { id: number; status: CaseStatus; title: string | null; created_at: string; safety_check?: ListSafetyCheck; mode?: CaseMode | string | null };
export type CaseDetail = CaseSummary & {
  statement?: Record<string, string | null> | null;
  disclaimer: string;
  safety?: Safety | null;
  pii_masked?: string[] | null;
  failure?: Failure | null;
  safety_check?: SafetyCheck;
  headcount?: number | null;
};
/** headcount: 사연에 나오는 사람 수(나와 연인 포함). 2명이면 보내지 않는다(서버 기본값 2). 3명부터는 플러스 회원만 쓸 수 있다. */
export type CaseInput = {
  title: string; event: string; own_view?: string; partner_view?: string; background?: string;
  question?: string; relationship_period?: string; mode?: CaseMode; headcount?: number;
};

export type Turn = { seq: number; topic: string; question: string; answer: string | null; answer_unknown: boolean; answered: boolean };
export type Questions = {
  status: CaseStatus; max_questions?: number; turns: Turn[]; pending_seq?: number | null; can_skip?: boolean;
  safety?: Safety | null; disclaimer: string; failure?: Failure | null; safety_check?: SafetyCheck;
};

export type Ground = { text: string; basis: 'STATED' | 'INFERRED' | string; ref?: string | null; quote?: string | null };
/** 제3자 한 사람(또는 '친구들'처럼 묶어서만 나온 사람들)의 몫. 책임이 드러나지 않은 사람은 percent 0 으로 온다. */
export type OtherShare = { label: string; who: string; role: string; percent: number };
/** 세 사람 이상 사연은 responsibility_a + responsibility_b + responsibility_others = 100 이고, others 의 percent 를 더하면 responsibility_others 다. 두 사람 사연은 0 과 []. */
export type Verdict = {
  result: 'SCORED' | 'DEFERRED' | string;
  responsibility_a: number | null; responsibility_b: number | null; trash_a: number | null;
  responsibility_others?: number; others?: OtherShare[];
  self_ground_idx?: number[]; // 본인(A) 행동 점수의 바탕인 grounds 번호
  grounds: Ground[]; limits: string; areas: { area: string; assessable: boolean; ground_idx: number[] }[];
};
export type Analysis = {
  persona_code: string; display_name: string;
  body: { headline: string; points: { claim: string; basis: string; evidence?: string | null }[]; advice: string; limits: string };
};
export type CoachingStatus = { status: 'PENDING' | 'READY' | 'NONE_APPROVED' | 'FAILED' | 'NOT_APPLICABLE' | string; code?: string | null };
export type BreakupAdvice = { persona_code: string; display_name: string; message: string };
export type CaseResult = {
  id: number; status: CaseStatus; verdict?: Verdict | null; analyses?: Analysis[] | null;
  coaching_status?: CoachingStatus | null; breakup_advice?: BreakupAdvice | null; safety?: Safety | null; disclaimer: string;
};

export type Plan = {
  id: number; case_id: number; behavior: string; label: string; status: string; note?: string | null;
  steps: { idx: number; text: string; done: boolean; done_at?: string | null }[];
};
export type Coaching = { case_status: CaseStatus; coaching_status: CoachingStatus; plans: Plan[]; note: string };

export type PublicMine = {
  id: number; case_id: number; status: 'DRAFT' | 'PENDING' | 'PUBLISHED' | 'REJECTED' | 'WITHDRAWN' | string;
  summary: string; content_version: number; vote_closes_at?: string | null; pii_masked?: string[] | null;
};
/** 철회 응답 (backend WithdrawOut): 안전 확인이 안 된 사연은 id·status 만 오고 나머지는 null 이다 (요약 없음). */
export type Withdrawn = {
  id: number; status: string; case_id?: number | null; summary?: string | null; content_version?: number | null;
  vote_closes_at?: string | null; published_at?: string | null; updated_at?: string | null;
};
export type VoteChoice = 'A_MORE' | 'B_MORE' | 'BOTH' | 'UNSURE';
export type VoteResult = { visible: boolean; final: boolean; min_sample: number; options: { choice: string; percent: number }[] };
export type AiResult = {
  result: string; responsibility_a: number | null; responsibility_b: number | null; limits: string; disclaimer: string; note: string;
  responsibility_others?: number; // 공개 화면에는 합계만 온다 (사람별 목록은 공개하지 않는다)
};
export type PublicItem = {
  id: number; summary: string; published_at: string; vote_closes_at?: string | null; closed: boolean; is_mine: boolean; voted: boolean;
};
export type PublicDetail = {
  id: number; status: string; summary: string; is_mine: boolean; closed: boolean;
  vote_options: { choice: string; label: string }[]; my_vote: string | null; can_vote: boolean;
  result: VoteResult; ai_result: AiResult | null; disclaimer: string; vote_closes_at?: string | null;
};

const post = <T>(path: string, body?: unknown) => call<T>('POST', path, body ?? {});

export type ConsentKind = 'CASE_AI_PROCESSING' | 'CASE_PUBLIC';
/** 서버가 정한 고지문(필드는 서버 cases/consent_notice.py). 앱은 받은 그대로 보여 준다. */
export type ConsentNotice = {
  title: string; purpose: string; items: string[]; masking: string; recipient: string; country: string;
  transfer_time_method: string; period: string; retention: string; refusal: string; withdrawal: string;
  safety_alert?: string; participation_record?: string; // AI 처리 고지에만 있다 (자해 신호 운영자 전달 · 참여자 종료 기록)
};
export type ConsentState = {
  kind: ConsentKind; current_version: string; notice: ConsentNotice;
  agreed: boolean; agreed_version: string | null; agreed_at: string | null;
};

export const consentApi = {
  list: () => call<ConsentState[]>('GET', '/cases/consents'),
  /** 사용자가 현재 고지문에 직접 동의한 동작에서만 부른다. version 은 서버가 준 current_version 이다. */
  grant: (kind: ConsentKind, version: string) => post<ConsentState>('/cases/consents', { kind, version }),
  withdraw: (kind: ConsentKind) => call<void>('DELETE', `/cases/consents/${kind}`),
};
export const stateOf = (list: ConsentState[] | null | undefined, kind: ConsentKind) => list?.find(c => c.kind === kind) ?? null;
export const isAgreed = (list: ConsentState[] | null | undefined, kind: ConsentKind) => !!stateOf(list, kind)?.agreed;

/** 서버 스위치. 값이 없으면 꺼진 것으로 본다. plus_enabled: 세 사람 이상 사연(플러스). */
export type CasesConfig = { dual_enabled: boolean; couple_enabled?: boolean; plus_enabled?: boolean; feature_name?: string };

export const casesApi = {
  list: () => call<CaseSummary[]>('GET', '/cases'),
  /** 둘이 함께(DUAL) 기능 공개 여부. 꺼져 있거나 읽지 못하면 앱은 혼자/둘이 선택·초대 코드 입력을 숨긴다. */
  config: () => call<CasesConfig>('GET', '/cases/config'),
  /** 내가 참여자(B)인 둘이 사연: 제목·작성자 없이 id·시각·공통 상태만. */
  participating: () => call<{ case_id: number; created_at: string; state: DualState | string }[]>('GET', '/cases/participating'),
  /** 사연이 지워져 끝난 내 참여 기록(30일 뒤 사라짐): 불투명한 기록 id·시각만, 사연 번호·상대 정보 없음. */
  participatingEnded: () => call<{ id: string; state: string; ended_at: string }[]>('GET', '/cases/participating/ended'),
  dismissEnded: (id: string) => call<void>('DELETE', `/cases/participating/ended/${encodeURIComponent(id)}`),
  create: (b: CaseInput) => post<CaseDetail>('/cases', b),
  get: (id: number) => call<CaseDetail>('GET', `/cases/${id}`),
  remove: (id: number) => call<void>('DELETE', `/cases/${id}`),
  questions: (id: number) => call<Questions>('GET', `/cases/${id}/questions`),
  answer: (id: number, seq: number, answer: string | null, unknown: boolean) =>
    post<{ status: CaseStatus; turn?: Turn; safety?: Safety; pii_masked?: string[] }>(`/cases/${id}/turns/${seq}`, {
      answer: unknown ? null : answer,
      unknown,
    }),
  skip: (id: number) => post<{ status: CaseStatus }>(`/cases/${id}/skip-questions`),
  retry: (id: number) => post<{ status: CaseStatus; safety_check?: SafetyCheck }>(`/cases/${id}/retry`),
  result: (id: number) => call<CaseResult>('GET', `/cases/${id}/result`),
  coaching: (id: number) => call<Coaching>('GET', `/cases/${id}/coaching`),
  check: (planId: number, idx: number, done: boolean) => post<Plan>(`/coaching/${planId}/checks/${idx}`, { done }),
};

// ---------------------------------------------------------------- 플러스 (세 사람 이상 사연)
export type PayMethod = 'CARD' | 'EASY' | 'PHONE';
export type PlusPlan = { name: string; price: number; period_days: number; free_people: number; max_people: number };
export type PlusMembership = { approval_no: string; method: PayMethod | string; price: number; paid_at: string; expires_at: string };
export type PlusState = { enabled: boolean; active: boolean; plan: PlusPlan; membership: PlusMembership | null };

/** 결제 정보는 수단 이름만 보낸다. 카드번호·전화번호는 화면에서 받지도, 보내지도 않는다. */
export const plusApi = {
  get: () => call<PlusState>('GET', '/cases/plus'),
  /** 이미 이용 중이면 새로 결제하지 않고 지금 상태가 그대로 온다. */
  checkout: (method: PayMethod) => post<PlusState>('/cases/plus/checkout', { method, agreed: true }),
  /** 바로 해지된다. 이용 중이 아니어도 오류가 아니다. */
  cancel: () => post<PlusState>('/cases/plus/cancel'),
};

// ---------------------------------------------------------------- 양측 진술 (DUAL)
export type DualState = 'INVITE_NEEDED' | 'INVITED' | 'JOINED' | 'CONFIRMED' | 'CHECKING' | 'COMPARED' | 'HELD' | 'ENDED';
export type DualStatus = Omit<S['DualStatusOut'], 'state' | 'safety'> & { state: DualState | string; safety?: Safety | null };
export type DualInvite = S['InviteOut'];
export type DualRedeemed = S['RedeemOut'];
export type DualCompare = Omit<S['CompareOut'], 'state' | 'safety'> & { state: DualState | string; safety?: Safety | null };
export type DualStatementInput = { event: string; own_view?: string; partner_view?: string; background?: string; question?: string };
export const COMPARE_DISCLAIMER = '두 분의 진술을 나란히 놓은 것일 뿐, 누가 맞는지 가리는 결과가 아니에요.';

export const dualApi = {
  /** 코드는 이 응답에서 한 번만 받는다. 저장하지 말고 화면 상태로만 둔다. */
  invite: (id: number) => post<DualInvite>(`/cases/${id}/invite`),
  revoke: (id: number) => call<void>('DELETE', `/cases/${id}/invite`),
  redeem: (code: string) => post<DualRedeemed>('/cases/invites/redeem', { code }),
  statement: (id: number, b: DualStatementInput) => post<DualStatus>(`/cases/${id}/statement`, b),
  confirm: (id: number, code: string) => post<DualStatus>(`/cases/${id}/dual/confirm`, { code }),
  renew: (id: number) => post<DualStatus>(`/cases/${id}/dual/link/renew`),
  status: (id: number) => call<DualStatus>('GET', `/cases/${id}/dual`),
  compare: (id: number) => call<DualCompare>('GET', `/cases/${id}/compare`),
  withdraw: (id: number) => post<DualStatus>(`/cases/${id}/dual/withdraw`),
  solo: (id: number) => post<CaseDetail>(`/cases/${id}/dual/solo`),
};

// ---------------------------------------------------------------- 커플 연결 (시시비비). 상대 계정 식별자는 어떤 응답에도 없다.
export type CoupleNotice = { version: string; notice: { title?: string; items?: string[]; [key: string]: unknown } };
export type CoupleLink = S['CoupleOut'];
export type CoupleInvite = S['CoupleInviteOut'];
export type CoupleRedeemed = S['CoupleRedeemOut'];
export type CoupleShare = S['CoupleShareOut'];
export type CoupleQuestion = S['CoupleQuestionOut'];
export type CoupleAnswers = S['CoupleAnswersOut'];
/** saved=false 는 보류(저장하지 않음): safety 안내는 입력한 사람에게만 온다. */
export type CoupleAnswerResult = Omit<S['CoupleAnswerOut'], 'safety'> & { safety?: Safety | null };

export const coupleApi = {
  notice: () => call<CoupleNotice>('GET', '/couples/notice'),
  /** 코드는 이 응답에서만 보인다. 화면 상태로만 들고 저장하지 않는다. */
  issue: (noticeVersion: string) => post<CoupleInvite>('/couples/invites', { notice_version: noticeVersion }),
  cancelInvite: (inviteId: number) => call<void>('DELETE', `/couples/invites/${inviteId}`),
  /** confirmation_code 는 이 응답에서만 보인다 (참여한 본인 화면 상태로만). */
  redeem: (code: string, noticeVersion: string) => post<CoupleRedeemed>('/couples/invites/redeem', { code, notice_version: noticeVersion }),
  list: () => call<CoupleLink[]>('GET', '/couples'),
  get: (id: number) => call<CoupleLink>('GET', `/couples/${id}`),
  confirm: (id: number, confirmationCode: string, noticeVersion: string) =>
    post<CoupleLink>(`/couples/${id}/confirm`, { confirmation_code: confirmationCode, notice_version: noticeVersion }),
  decline: (id: number) => post<void>(`/couples/${id}/decline`),
  end: (id: number) => call<void>('DELETE', `/couples/${id}`),
  shares: (id: number) => call<CoupleShare[]>('GET', `/couples/${id}/shares`),
  createShare: (id: number, caseId: number) => post<CoupleShare>(`/couples/${id}/shares`, { case_id: caseId, item: 'VERDICT' }),
  approveShare: (id: number, shareId: number, approvalVersion: string) =>
    post<CoupleShare>(`/couples/${id}/shares/${shareId}/approve`, { approval_version: approvalVersion }),
  revokeShare: (id: number, shareId: number) => call<void>('DELETE', `/couples/${id}/shares/${shareId}`),
  answers: (id: number) => call<CoupleAnswers>('GET', `/couples/${id}/answers`),
  submitAnswer: (id: number, code: string, answer: string) =>
    call<CoupleAnswerResult>('PUT', `/couples/${id}/answers/${encodeURIComponent(code)}`, { answer }),
};

export const publicApi = {
  mine: (caseId: number) => call<PublicMine>('GET', `/cases/${caseId}/public`),
  publish: (caseId: number) => post<PublicMine>(`/cases/${caseId}/publish`),
  edit: (id: number, summary: string) => call<PublicMine>('PATCH', `/public-cases/${id}`, { summary }),
  submit: (id: number, content_version: number) => post<PublicMine>(`/public-cases/${id}/submit`, { content_version }),
  withdraw: (id: number) => post<Withdrawn>(`/public-cases/${id}/withdraw`),
  list: (cursor?: string | null) =>
    call<{ items: PublicItem[]; next_cursor: string | null }>('GET', '/public-cases', undefined, { cursor: cursor ?? undefined }),
  get: (id: number) => call<PublicDetail>('GET', `/public-cases/${id}`),
  vote: (id: number, choice: string) => post<PublicDetail>(`/public-cases/${id}/votes`, { choice }),
  report: (id: number, reason: string) => post<unknown>(`/public-cases/${id}/report`, { reason }),
};

// ---------------------------------------------------------------- 화면 로직 (순수 함수: 테스트 대상)

/** 공개 요약 422 사유 코드 → 쉬운 문구. */
const REASON_TEXT: Record<string, string> = {
  DATE: '날짜·시간은 “얼마 전”, “저녁쯤”처럼 일반적인 표현으로 바꿔 주세요.',
  PLACE: '장소(역·가게·건물·주소)는 “근처 카페”, “집 앞”처럼 일반적인 표현으로 바꿔 주세요.',
  CLASS: '반·기수는 빼거나 “같은 교육장”처럼 일반적인 표현으로 바꿔 주세요.',
  CAMPUS: '캠퍼스 이름은 빼거나 “같은 캠퍼스”처럼 바꿔 주세요.',
  NAME: '이름은 A, B처럼 바꿔 주세요.',
  DIGITS: '숫자(전화번호·계좌 등)는 빼 주세요.',
  AT: '이메일·계정 주소는 빼 주세요.',
  URL: '링크는 빼 주세요.',
  SNS_ID: 'SNS 아이디는 빼 주세요.',
  REMOVED: '가려진 부분이 있어요. 그 부분을 다른 표현으로 바꿔 써 주세요.',
  PROFANITY: '거친 표현을 순화해 주세요.',
  INSULT: '상대를 깎아내리는 표현을 줄여 주세요.',
  APPEARANCE_ABUSE: '외모를 비하하는 표현을 빼 주세요.',
  SEXUAL_HARASSMENT: '성적인 표현을 빼 주세요.',
  HATE_SPEECH: '혐오로 읽힐 수 있는 표현을 빼 주세요.',
  HARASSMENT: '괴롭힘으로 읽힐 수 있는 표현을 줄여 주세요.',
  THREAT: '위협으로 읽힐 수 있는 표현을 빼 주세요.',
  TARGETED_ATTACK: '특정인을 겨냥한 표현을 줄여 주세요.',
  CONTACT: '연락처는 적을 수 없어요.',
  PERSONAL_INFO: '개인정보로 보이는 부분을 빼 주세요.',
};

/** 요약 저장·제출 오류에서 보여 줄 문구 목록. 서버가 reasons / reason_codes 로 준 종류를 하나씩 풀어 쓴다. */
export function summaryErrorMessages(err: ApiError): string[] {
  const body = err.body as unknown as { reasons?: string[]; reason_codes?: string[] };
  const codes = [...(body.reasons ?? []), ...(body.reason_codes ?? [])];
  const out: string[] = [];
  for (const c of codes) {
    const m = REASON_TEXT[c];
    if (m && !out.includes(m)) {
      out.push(m);
    }
  }
  if (out.length === 0) {
    out.push(err.message);
  }
  return out;
}

/** 투표 결과를 그릴 때: 표본이 모자라면 숨김 문구, 아니면 막대. */
export function voteResultView(r: VoteResult): { hidden: true; text: string } | { hidden: false; bars: { choice: string; percent: number }[]; note: string } {
  if (!r.visible) {
    return { hidden: true, text: `${r.min_sample}명 이상 참여하면 공개돼요` };
  }
  return { hidden: false, bars: r.options, note: r.final ? '투표가 마감된 최종 결과예요' : '결과는 조금씩 갱신돼요' };
}
