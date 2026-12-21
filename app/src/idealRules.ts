/**
 * 원하는 특성 고르는 방식 (2026-12-21, 기능명세서 Q20). 앱과 웹이 함께 쓴다.
 *
 * 화면에서는 특성마다 하나만 고른다.
 * - level : 그 특성 자체에 선호~제외 5단계 (예: 흡연 → 선호하지 않는다)
 * - one   : 원하는 값 하나 (예: 데이트 빈도 → 주 1회). 비워 두면 상관없음
 * - many  : 원하는 값 여러 개 (종교). 비워 두면 상관없음
 *
 * 서버에는 지금처럼 '상대 값별 단계' 행으로 저장한다(점수 엔진·DB 규칙은 그대로).
 */

export type Level = 'PREFER' | 'OK' | 'NEUTRAL' | 'DISLIKE' | 'EXCLUDE';
export type Row = { factor: string; value_code: string; level: Level };

export type Rule =
  | { kind: 'level'; has: string[]; none: string[] }
  | { kind: 'one'; order: string[]; any: boolean }
  | { kind: 'many' };

/** has = 그 특성이 '있는' 값(가끔 포함), none = 없는 값. order = 가까운 값끼리 이웃하게 놓은 순서. */
export const RULES: Record<string, Rule> = {
  SMOKING: { kind: 'level', has: ['SOMETIMES', 'YES'], none: ['NON'] },
  DRINKING: { kind: 'level', has: ['SOMETIMES', 'OFTEN'], none: ['NONE'] },
  TATTOO: { kind: 'level', has: ['HAS'], none: ['NONE'] },
  CLUB: { kind: 'level', has: ['SOMETIMES', 'OFTEN'], none: ['NEVER'] },
  OPPOSITE_FRIEND: { kind: 'level', has: ['HAS'], none: ['NONE'] },
  EX_CONTACT: { kind: 'level', has: ['YES'], none: ['NO'] },
  ONE_ON_ONE: { kind: 'level', has: ['OK'], none: ['NOT_OK'] },
  PIERCING: { kind: 'level', has: ['HAS'], none: ['NONE'] },
  LIFE_PATTERN: {
    kind: 'one',
    order: ['MORNING', 'FLEX', 'NIGHT'],
    any: false,
  },
  CONTACT_FREQ: {
    kind: 'one',
    order: ['OFTEN', 'MODERATE', 'RARE'],
    any: true,
  },
  DATE_FREQ: {
    kind: 'one',
    order: ['WEEKLY_4PLUS', 'WEEKLY_2_3', 'WEEKLY', 'BIWEEKLY'],
    any: true,
  },
  PERSONAL_TIME: {
    kind: 'one',
    order: ['DAILY', 'WEEK_3_4', 'WEEK_1_2', 'RARE'],
    any: true,
  },
  RELIGION: { kind: 'many' },
};

/** level 규칙에서 특성이 '없는' 값에 줄 단계. 예: 흡연 '선호하지 않는다' → 비흡연은 선호. */
const NONE_LEVEL: Record<Level, Level> = {
  PREFER: 'NEUTRAL',
  OK: 'OK',
  NEUTRAL: 'NEUTRAL',
  DISLIKE: 'PREFER',
  EXCLUDE: 'PREFER',
};

/** 화면 선택값: level → 단계, one → 값 코드, many → 값 코드 목록. 고르지 않았으면 null / 빈 목록. */
export type Pick = Level | string | string[] | null;

export function ruleOf(factor: string, codes: string[]): Rule {
  return RULES[factor] ?? { kind: 'one', order: codes, any: true };
}

export function toRows(factor: string, codes: string[], pick: Pick): Row[] {
  const rule = ruleOf(factor, codes);
  const row = (value_code: string, level: Level): Row => ({
    factor,
    value_code,
    level,
  });
  if (rule.kind === 'level') {
    if (!pick || Array.isArray(pick) || pick === 'NEUTRAL') {
      return []; // 상관없음은 점수에 넣지 않는다
    }
    const level = pick as Level;
    return [...rule.has.map(c => row(c, level)), ...rule.none.map(c => row(c, NONE_LEVEL[level]))].filter(r =>
      codes.includes(r.value_code),
    );
  }
  if (rule.kind === 'one') {
    if (!pick || Array.isArray(pick)) {
      return [];
    }
    const want = rule.order.indexOf(pick);
    if (want < 0) {
      return [];
    }
    return rule.order
      .filter(c => codes.includes(c))
      .map(c => {
        const gap = Math.abs(rule.order.indexOf(c) - want);
        return row(c, gap === 0 ? 'PREFER' : gap === 1 ? 'NEUTRAL' : 'DISLIKE');
      });
  }
  const chosen = Array.isArray(pick) ? pick.filter(c => codes.includes(c)) : [];
  return chosen.length ? codes.map(c => row(c, chosen.includes(c) ? 'PREFER' : 'DISLIKE')) : [];
}

/** 저장된 행 → 화면 선택값. */
export function fromRows(factor: string, codes: string[], rows: Row[]): Pick {
  const rule = ruleOf(factor, codes);
  const mine = rows.filter(r => r.factor === factor);
  if (rule.kind === 'level') {
    return mine.find(r => rule.has.includes(r.value_code))?.level ?? null;
  }
  if (rule.kind === 'one') {
    return mine.find(r => r.level === 'PREFER')?.value_code ?? null;
  }
  return mine.filter(r => r.level === 'PREFER').map(r => r.value_code);
}

export type FactorLike = { code: string; options: { code: string }[] };

export function allRows(factors: FactorLike[], picks: Record<string, Pick>): Row[] {
  return factors.flatMap(f =>
    toRows(
      f.code,
      f.options.map(o => o.code),
      picks[f.code] ?? null,
    ),
  );
}

export function allPicks(factors: FactorLike[], rows: Row[]): Record<string, Pick> {
  return Object.fromEntries(
    factors.map(f => [
      f.code,
      fromRows(
        f.code,
        f.options.map(o => o.code),
        rows,
      ),
    ]),
  );
}

/** 제외를 고른 특성 수 (안내 문구용). */
export function excludedCount(picks: Record<string, Pick>): number {
  return Object.values(picks).filter(p => p === 'EXCLUDE').length;
}
