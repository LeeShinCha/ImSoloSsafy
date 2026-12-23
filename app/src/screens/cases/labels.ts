import type { CaseStatus, CaseSummary } from '../../api/cases';
import type { Tone } from './parts';

export const STATUS_LABEL: Record<CaseStatus, string> = {
  RECEIVED: '정리하는 중',
  QUESTIONING: '질문 중',
  READY: '분석 준비 중',
  ANALYZING: '분석하는 중',
  COMPLETED: '결과 나옴',
  DEFERRED: '판단 보류',
  FAILED: '처리 실패',
  SAFETY_REDIRECT: '안전 안내',
};

/** 판정 캐릭터의 역할 이름 (표시 이름은 서버가 준다: 싸장훈·싸은영·싸문철·싸형욱). 캐릭터 이름 옆에 역할을 함께 보여 준다. */
export const PERSONA_ROLE: Record<string, string> = {
  REALITY: '현실 판단가', MIND: '마음 분석가', RESPONSIBILITY: '책임 분석가', COACH: '행동 코치',
};

/** "싸장훈 · 현실 판단가" (알 수 없는 코드는 이름만). */
export function personaLabel(code: string, displayName: string): string {
  const role = PERSONA_ROLE[code];
  return role ? `${displayName} · ${role}` : displayName;
}

export const VOTE_LABEL: Record<string, string> = {
  A_MORE: 'A가 더', B_MORE: 'B가 더', BOTH: '둘 다', UNSURE: '판단하기 어려워요',
};

/** 사연 상태에 맞는 첫 화면. */
export function routeFor(status: CaseStatus, mode?: string | null): string {
  if (mode === 'DUAL') return 'CaseDualStatus'; // 둘이 쓴 사연은 혼자 분석의 결과·코칭·공개 화면으로 보내지 않는다
  if (status === 'COMPLETED' || status === 'DEFERRED') return 'CaseResult';
  if (status === 'SAFETY_REDIRECT') return 'CaseSafety';
  return 'CaseQuestions';
}

/** 목록 줄의 상태 문구. 끝난 사연이라도 안전 확인이 안 끝났으면 '결과 나옴' 대신 확인 상태를 보여 준다. */
const DUAL_LABEL: Partial<Record<CaseStatus, string>> = { COMPLETED: '비교 결과 나옴', DEFERRED: '판단 보류', SAFETY_REDIRECT: '안전 안내' };

const PART_LABEL: Record<string, string> = {
  JOINED: '연결 확인 중', CONFIRMED: '내 입장 쓰기', CHECKING: '비교 진행 중', COMPARED: '비교 결과 나옴', HELD: '판단 보류', ENDED: '비교 종료',
};
/** 참여 중인 비교 줄: 제목 없이 공통 상태만. */
export const participatingLabel = (state: string) => `둘이 · ${PART_LABEL[state] ?? '비교 진행 중'}`;

export function listStatusLabel(c: Pick<CaseSummary, 'status' | 'safety_check' | 'mode'>): string {
  if (c.mode === 'DUAL') return `둘이 · ${DUAL_LABEL[c.status] ?? '비교 진행 중'}`;
  if (c.safety_check === 'UNCERTAIN') return '안전 확인 필요';
  if (c.safety_check === 'RUNNING') return '안전 확인 중';
  return STATUS_LABEL[c.status] ?? c.status;
}

/** 목록 줄 상태의 강조: 답할 차례이거나 결과가 나왔으면 main, 다시 확인해야 하면 warn. */
export function listStatusTone(c: Pick<CaseSummary, 'status' | 'safety_check' | 'mode'>): Tone {
  if (c.mode === 'DUAL') return c.status === 'COMPLETED' ? 'main' : 'plain';
  if (c.safety_check) return c.safety_check === 'UNCERTAIN' ? 'warn' : 'plain';
  if (c.status === 'FAILED') return 'warn';
  return c.status === 'QUESTIONING' || c.status === 'COMPLETED' ? 'main' : 'plain';
}

// ---------------------------------------------------------------- 판정 기준 r1 (2026-12-22) 표시 상수
// 결과의 rubric_version 에 따라 표시를 가른다. r1·r2 와 r2-g1(세 사람 이상)만 지금 표시를 쓰고, r0-draft·버전 없음·모르는 버전은 예전 표시를 그대로 쓴다 (다시 계산하지 않는다).
const CURRENT_RUBRICS: readonly string[] = ['r1', 'r2', 'r2-g1'];
export const isLegacyRubric = (version?: string | null): boolean => !version || !CURRENT_RUBRICS.includes(version);

/** 평가 영역 9개: 화면 이름과 판단 가능 기준 (코드·순서는 서버 AREAS 와 같다). */
export const AREA_ORDER = [
  'PRIOR_AGREEMENT', 'ACTUAL_BEHAVIOR', 'REPETITION', 'PARTNER_RESPONSE', 'CONTEXT',
  'COMMUNICATION', 'EMOTIONAL_IMPACT', 'ACCOUNTABILITY', 'SAFETY_SIGNAL',
] as const;
export const AREA_LABEL: Record<string, string> = {
  PRIOR_AGREEMENT: '사전 합의', ACTUAL_BEHAVIOR: '실제 행동', REPETITION: '반복 여부',
  PARTNER_RESPONSE: '상대의 대응·설명(A가 전한 내용)', CONTEXT: '전후 상황', COMMUNICATION: '의사소통 방식',
  EMOTIONAL_IMPACT: '감정에 미친 영향', ACCOUNTABILITY: '책임 인정과 수습', SAFETY_SIGNAL: '안전 관련 단서',
};
export const AREA_DEFINITION: Record<string, string> = {
  PRIOR_AGREEMENT: '사건 전에 두 사람이 합의한 내용과 이 사건에 적용되는 범위가 구체적으로 적혀 있어야 해요.',
  ACTUAL_BEHAVIOR: '누가 무엇을 했거나 말했는지 구체적으로 알 수 있어야 해요. 성격 평가나 동기 추측은 제외해요.',
  REPETITION: '같은 종류의 행동이 구별되는 두 번 이상의 사례나 횟수·기간으로 적혀 있어야 해요.',
  PARTNER_RESPONSE: '사건에 대한 상대의 반응이나 설명을 A가 전한 구체적인 말·행동으로 볼 수 있어야 해요.',
  CONTEXT: '행동의 의미를 바꾸는 선후관계·제약·예외가 구체적으로 적혀 있어야 해요.',
  COMMUNICATION: '요청·거절·응답을 전달한 구체적인 발언이나 대화 순서가 있어야 해요.',
  EMOTIONAL_IMPACT: '누가 어떤 감정을 표현했는지가 사건과 연결돼야 해요. 감정의 크기는 책임의 근거로 삼지 않아요.',
  ACCOUNTABILITY: '사건 뒤 인정·사과·정정·재발 방지 행동 또는 구체적인 책임 회피가 적혀 있어야 해요.',
  SAFETY_SIGNAL: '안전 절차에서 확인할 구체적 진술이 있을 때만 표시해요. 표시되지 않았다고 안전이 확인됐다는 뜻은 아니에요.',
};

/** 책임 비율 문구 (r1). 높은 쪽 비율 기준: 50~55 / 60~65 / 70~80 / 85~90. 서버가 5% 단위·최대 90% 로 준다. */
export function responsibilityText(a: number, b: number): string {
  const hi = Math.max(a, b);
  const who = a >= b ? 'A' : 'B';
  if (hi < 58) return '이 사건에서 두 사람의 책임 비중이 비슷해 보여요.';
  if (hi < 68) return `이 사건에서 ${who} 쪽 책임 비중이 조금 더 커 보여요.`;
  if (hi < 83) return `이 사건에서 ${who} 쪽 책임 비중이 더 커 보여요.`;
  return `작성자의 진술을 기준으로, 이 사건의 주된 책임은 ${who} 쪽에 있어 보여요.`;
}

/** 본인 행동 점수 ('내 행동 돌아보기') 구간 문구 (r1): 0 / 1~29 / 30~59 / 60~79 / 80~100. */
export const SELF_SCORE_TITLE = '내 행동 돌아보기';
export function selfScoreText(score: number): string {
  if (score <= 0) return '이 사연의 진술에서 개선이 필요한 행동은 드러나지 않았어요.';
  if (score < 30) return '가볍게 돌아볼 행동이 있어요.';
  if (score < 60) return '바꿔 볼 만한 행동이 있어요.';
  if (score < 80) return '우선 돌아볼 행동이 있어요.';
  return '같은 행동이 반복되지 않도록 구체적인 변화를 계획해 보세요.';
}

// ---------------------------------------------------------------- 세 사람 이상 사연 (r2-g1)
/** 이름표: 나는 A, 연인은 B, 다른 사람은 나온 순서대로 C 부터. */
export const nameTags = (headcount: number): string[] => 'ABCDEFGHIJ'.slice(0, Math.max(0, headcount)).split('');

type Portion = { label: string; percent: number };
/** 세 사람 이상일 때의 책임 비중 문구. 가장 큰 몫과 5%p 안이면 비슷한 것으로 본다.
 *  따로 보면 A·B 가 크지만 제3자 여러 명의 작은 몫을 합치면 그보다 클 때는 합친 몫을 말한다. */
export function peopleText(a: number, b: number, others: Portion[]): string {
  const all = [{ label: 'A', percent: a }, { label: 'B', percent: b }, ...others].filter(x => x.percent > 0);
  const hi = Math.max(...all.map(x => x.percent));
  const top = all.filter(x => hi - x.percent <= 5);
  if (100 - a - b > hi && top.every(x => x.label === 'A' || x.label === 'B')) return '이 사건에서는 다른 사람들의 책임을 합친 비중이 가장 커 보여요.';
  if (top.length === 1) return `이 사건에서 ${top[0].label} 쪽 책임 비중이 가장 커 보여요.`;
  if (top.length === all.length) return `이 사건에서 ${all.length === 2 ? '두 사람' : '모두'}의 책임 비중이 비슷해 보여요.`;
  return `이 사건에서 ${top.map(x => x.label).join('·')} 쪽 책임 비중이 비슷하게 커 보여요.`;
}

/** 나와 상대의 비율만으로는 100 이 되지 않는 까닭. 웹은 화면 위쪽(판정단)에 '나 a% · 상대 b%' 만 나오므로 그 숫자에서 이어 말한다. */
export function peopleSumText(a: number, b: number, others: Portion[]): string {
  const rest = 100 - a - b;
  if (rest <= 0) return '다른 사람의 책임은 드러나지 않아서, 나와 상대의 비율만으로 100%예요.';
  const names = others.filter(x => x.percent > 0).map(x => x.label).join('·') || '다른 사람';
  return `나 ${a}%와 상대 ${b}%를 뺀 나머지 ${rest}%는 ${names}의 몫이에요. 모두 합치면 100%예요.`;
}
export const NO_SHARE_TEXT = '이 갈등에 책임이 드러나지 않았어요.';
/** 사람별 책임 비중 아래에 늘 붙는 두 문장 (판정 기준 담당이 정한 문구 그대로). */
export const PEOPLE_NOTES = ['제3자의 이야기는 글쓴이가 전한 내용만 보고 정리했어요.', '제3자의 몫이 있어도 A와 B가 스스로 한 선택은 그대로 돌아봐야 해요.'] as const;
