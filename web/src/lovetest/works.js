// 여섯 작품의 차례와 목록 카드 자료.
import catButler from './data/cat-butler.js';
import empress from './data/empress.js';
import firstImpression from './data/first-impression.js';
import marriage from './data/marriage.js';
import officeRomance from './data/office-romance.js';
import relationshipBalance from './data/relationship-balance.js';

const all = [firstImpression, catButler, relationshipBalance, marriage, empress, officeRomance];

export const WORKS = Object.fromEntries(all.map(work => [work.id, work]));

/** 목록 카드: id, title, lead(한 줄), length(분량), group('가볍게 테스트' | '이야기 속으로'), shelf(카드 그림) */
export const LOVETESTS = all.map(({ id, title, lead, length, kind, shelf }) => ({
  id, title, lead, length, group: kind === 'story' ? '이야기 속으로' : '가볍게 테스트', shelf,
}));
