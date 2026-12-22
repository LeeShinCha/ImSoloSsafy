// 비교·커플 기능의 서비스 이름. 사용자 결정 2026-12-22: 일단 '시시비비', 나중에 바꿀 수 있게 한 곳만 고친다.
// 서버는 GET /cases/config 의 feature_name 으로 같은 이름을 내려 준다 (backend/cases/branding.py). 값이 없으면 이 기본값을 쓴다.
// 화면마다 따로 config 를 읽지 않는다: 이미 config 를 읽는 곳(useDualEnabled)이 받은 값을 여기에 기억해 두고, 화면은 getFeatureName() 으로 읽는다.
export const DEFAULT_FEATURE_NAME = '시시비비';

let current = DEFAULT_FEATURE_NAME;

export const featureNameFrom = (cfg?: { feature_name?: string | null } | null): string =>
  (typeof cfg?.feature_name === 'string' && cfg.feature_name.trim()) || DEFAULT_FEATURE_NAME;

/** config 응답을 받았을 때 한 번 기억한다 (없으면 기본값). */
export const rememberFeatureName = (cfg?: { feature_name?: string | null } | null): string => (current = featureNameFrom(cfg));

/** 지금 알고 있는 서비스 이름 (config 를 아직 못 읽었으면 기본값). */
export const getFeatureName = (): string => current;
