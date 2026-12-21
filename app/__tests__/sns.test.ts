import { snsAudiences, snsVisibility } from '../src/labels';

test('SNS를 보여 줄 사람: 두 칸을 따로 또는 함께 고른다', () => {
  expect(snsVisibility([])).toBe('HIDDEN');
  expect(snsVisibility(['MATCHED'])).toBe('MATCHED_ONLY');
  expect(snsVisibility(['CARD'])).toBe('CARD_ONLY');
  expect(snsVisibility(['MATCHED', 'CARD'])).toBe('RECOMMENDED');
  for (const v of ['HIDDEN', 'MATCHED_ONLY', 'CARD_ONLY', 'RECOMMENDED'] as const) {
    expect(snsVisibility(snsAudiences(v))).toBe(v);
  }
  expect(snsAudiences(undefined)).toEqual(['MATCHED']); // 기본값
});
