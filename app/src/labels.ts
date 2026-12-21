// 서버 코드 → 화면 글자
export const CAMPUSES = [
  ['SEOUL', '서울'],
  ['DAEJEON', '대전'],
  ['GUMI', '구미'],
  ['GWANGJU', '광주'],
  ['BUSAN', '부울경'],
] as const;
export const GENDERS = [
  ['MALE', '남성'],
  ['FEMALE', '여성'],
] as const;
export const RELIGIONS = [
  ['NONE', '없음'],
  ['CHRISTIAN', '개신교'],
  ['CATHOLIC', '천주교'],
  ['BUDDHIST', '불교'],
  ['OTHER', '기타'],
] as const;
export const SNS_VISIBILITY = [
  ['HIDDEN', '숨기기'],
  ['MATCHED_ONLY', '매칭된 사람에게'],
  ['RECOMMENDED', '추천 카드부터'],
] as const;
export const DATE_STYLES = [
  ['CAFE', '카페'],
  ['WALK', '산책'],
  ['MOVIE', '영화'],
  ['SHOW', '공연·전시'],
  ['SPORTS', '운동'],
  ['HOME', '집에서'],
  ['GAME', '게임'],
  ['TRAVEL', '여행'],
  ['STUDY', '같이 공부'],
] as const;
export const LEVELS = [
  ['PREFER', '선호'],
  ['OK', '괜찮음'],
  ['NEUTRAL', '상관없음'],
  ['DISLIKE', '비선호'],
  ['EXCLUDE', '제외'],
] as const;
export const REPORT_REASONS = [
  ['THREAT_HARASSMENT', '위협·괴롭힘'],
  ['ABUSE', '욕설·비하'],
  ['SEXUAL_HATE', '성희롱·혐오'],
  ['TARGETING_PRIVACY', '개인정보 노출'],
  ['FAKE', '사칭·거짓 정보'],
  ['SPAM', '광고·도배'],
  ['OTHER', '기타'],
] as const;
/** 이상형 우선순위 (2026-12-21, 예전 TOP 5). 4개만 고른다. 사랑의 언어는 고르지 않는다. */
export const PRIORITY_FACTORS = [
  ['INTERESTS', '취미', '같은 취미가 있는지'],
  ['LIFESTYLE', '생활습관', '생활습관이 내 선호에 맞는지'],
  ['IDEAL', '이상형', '내가 고른 선호에 얼마나 맞는지'],
  ['VALUES', '가치관 (20문답 기준)', '가치관 20문항의 괜찮다·안 괜찮다 답이 얼마나 같은지'],
] as const;
/** 저장된 순위가 지금 고를 수 있는 4개와 맞으면 그대로, 아니면 기본 순서. */
export function priorityOrder(saved: string[]): string[] {
  const codes: string[] = PRIORITY_FACTORS.map(([c]) => c);
  const kept = saved.filter(c => codes.includes(c));
  return kept.length === codes.length ? kept : codes;
}
export const VALUE_CATEGORY_FALLBACK = '가치관';
export const CONSENTS: Record<string, string> = {
  TERMS: '이용약관',
  PRIVACY: '개인정보 처리방침',
  COMMUNITY_POLICY: '커뮤니티 운영정책',
  DATING_ADULT: '연애 매칭 참여 (성인)',
  SENSITIVE_RELIGION: '종교 정보 처리 (민감정보)',
  PHOTO_PROCESSING: '사진 처리와 검수',
  CASE_AI_PROCESSING: '사연 AI 처리',
  CASE_PUBLIC: '사연 공개',
  PUSH: '푸시 알림',
};

export function labelOf(pairs: readonly (readonly [string, string])[], code: string | null | undefined) {
  return pairs.find(([c]) => c === code)?.[1] ?? code ?? '';
}
