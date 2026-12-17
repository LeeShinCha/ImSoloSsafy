import { LOVE_TYPES } from '../src/content/loveTypes';

test('잘 맞는·맞춰 가는 유형은 서로 같은 관계이고 다른 네 유형을 빠짐없이 나눈다', () => {
  for (const [type, info] of Object.entries(LOVE_TYPES)) {
    const rest = Object.keys(LOVE_TYPES).filter(t => t !== type);
    expect([...info.good, ...info.adjust].sort()).toEqual(rest.sort());
    info.good.forEach(t => expect(LOVE_TYPES[t].good).toContain(type));
    info.adjust.forEach(t => expect(LOVE_TYPES[t].adjust).toContain(type));
  }
});
