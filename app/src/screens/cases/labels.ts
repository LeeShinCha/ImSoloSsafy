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
export function routeFor(status: CaseStatus): string {
  if (status === 'COMPLETED' || status === 'DEFERRED') return 'CaseResult';
  if (status === 'SAFETY_REDIRECT') return 'CaseSafety';
  return 'CaseQuestions';
}

/** 목록 줄의 상태 문구. 끝난 사연이라도 안전 확인이 안 끝났으면 '결과 나옴' 대신 확인 상태를 보여 준다. */
export function listStatusLabel(c: Pick<CaseSummary, 'status' | 'safety_check'>): string {
  if (c.safety_check === 'UNCERTAIN') return '안전 확인 필요';
  if (c.safety_check === 'RUNNING') return '안전 확인 중';
  return STATUS_LABEL[c.status] ?? c.status;
}
