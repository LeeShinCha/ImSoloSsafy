import type { CaseStatus, CaseSummary } from '../../api/cases';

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
