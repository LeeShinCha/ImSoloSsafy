export const TIME_SLOTS: [string, string][] = [
  ['WEEKDAY_LUNCH', '평일 점심'],
  ['WEEKDAY_EVENING', '평일 저녁'],
  ['WEEKEND_DAY', '주말 낮'],
  ['WEEKEND_EVENING', '주말 저녁'],
];
export const MEET_MODES: [string, string][] = [['ONLINE', '온라인'], ['OFFLINE', '오프라인'], ['BOTH', '둘 다']];
export const GROUP_SIZES: [string, string][] = [['ONE', '1:1'], ['SMALL', '2~4명'], ['LARGE', '5명 이상'], ['ANY', '상관없음']];
export const LIFE: [string, string][] = [['MORNING', '아침형'], ['NIGHT', '저녁형'], ['FLEX', '유동적']];
export const CAMPUSES: [string, string][] = [
  ['SEOUL', '서울'], ['DAEJEON', '대전'], ['GUMI', '구미'], ['GWANGJU', '광주'], ['BUSAN', '부울경'],
];
export const PURPOSES: [string, string][] = [['FRIEND', '친구'], ['HOBBY', '취미 활동'], ['DATING', '소개팅']];
export const RELATIONSHIPS: [string, string][] = [['FRIEND', '친구'], ['CLASSMATE', '같은 반'], ['STUDY', '스터디'], ['OTHER', '기타']];

/** 서버가 준 추천 이유 코드 → 사람이 읽는 말 */
export const REASONS: [string, string][] = [
  ['COMMON_INTEREST', '좋아하는 게 겹쳐요'], ['SAME_TIME', '시간이 맞아요'], ['SAME_AREA', '가까운 동네예요'],
  ['SAME_CAMPUS', '같은 캠퍼스예요'], ['BOTH_ONLINE', '온라인으로 만날 수 있어요'], ['SAME_LIFE_PATTERN', '생활 시간이 비슷해요'],
];

export const label = (pairs: [string, string][], code?: string | null) => pairs.find(p => p[0] === code)?.[1] ?? code ?? '';

export function toggle<T>(list: T[], v: T): T[] {
  return list.includes(v) ? list.filter(x => x !== v) : [...list, v];
}
