// 움직임을 멈출지. 누르기 전에는 기기의 ‘움직임 줄이기’ 설정을 따르고, 한 번 누르면 여섯 테스트가 함께 따른다.
const reduced = matchMedia('(prefers-reduced-motion: reduce)');
let chosen = null;

export const isStill = () => chosen ?? reduced.matches;
export const setStill = value => {
  chosen = value;
};
