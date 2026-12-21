import {
  CHARACTER_ART,
  CHARACTER_CODES,
  CHARACTERS,
  COMBOS,
  characterTags,
  withIeyo,
} from '../src/content/characters';

const AXES = ['words', 'quality_time', 'gifts', 'service', 'touch'];

describe('연애 캐릭터 20종', () => {
  it('남녀 10종씩, 그림과 설명이 모두 있다', () => {
    expect(CHARACTER_CODES).toHaveLength(20);
    for (const code of CHARACTER_CODES) {
      const c = CHARACTERS[code];
      expect(c.name && c.personality && c.traits && c.goodReason && c.adjustReason).toBeTruthy();
      expect(CHARACTER_ART[code]).toBeDefined();
      expect(c.combo).toBeGreaterThanOrEqual(1);
      expect(c.combo).toBeLessThanOrEqual(10);
    }
  });

  it('조합 10개가 사랑의 언어 두 축의 모든 짝을 한 번씩 덮는다', () => {
    const pairs = Object.values(COMBOS).map(p => [...p].sort().join('+'));
    expect(new Set(pairs).size).toBe(10);
    const expected: string[] = [];
    AXES.forEach((a, i) => AXES.slice(i + 1).forEach(b => expected.push([a, b].sort().join('+'))));
    expect([...pairs].sort()).toEqual(expected.sort());
  });

  it('잘 맞는·맞춰 갈 캐릭터는 실제 코드이고 다른 성별이다', () => {
    for (const code of CHARACTER_CODES) {
      const c = CHARACTERS[code];
      for (const other of [...c.good, ...c.adjust]) {
        expect(CHARACTERS[other]).toBeDefined();
        expect(CHARACTERS[other].gender).not.toBe(c.gender);
      }
    }
  });

  it('해시태그는 조합의 두 축', () => {
    expect(characterTags('M01')).toBe('#말 #시간');
    expect(characterTags('F10')).toBe('#스킨십 #선물');
    expect(characterTags('X99')).toBe('');
  });

  it('이에요/예요를 받침에 맞춘다', () => {
    expect(withIeyo('리디 재질 집착광공')).toBe('리디 재질 집착광공이에요');
    expect(withIeyo('직진 골든리트리버')).toBe('직진 골든리트리버예요');
    expect(withIeyo('그냥 돼공')).toBe('그냥 돼공이에요');
  });
});
