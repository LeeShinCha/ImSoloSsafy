import type { CaseStatus } from '../../api/cases';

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
