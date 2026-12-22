// 상황 그림의 이름표. 이름은 <테스트 id>-00(표지) · -01…(장면) · -r1…(결과)이다.
import catButler from './cat-butler.js';
import firstImpression from './first-impression.js';
import marriage from './marriage.js';
import relationshipBalance from './relationship-balance.js';
import { asUrl, draw } from './kit.js';

export const SCENES = { ...firstImpression, ...catButler, ...marriage, ...relationshipBalance };

/** 화면에 나올 때 그린다. 91장을 미리 만들지 않고, 한 번 그린 것은 그대로 다시 쓴다. */
const made = new Map();
export function sceneUrl(name, mode = null) {
  const key = `${name}|${mode}`;
  if (!made.has(key)) made.set(key, SCENES[name] ? asUrl(draw(SCENES[name], mode)) : '');
  return made.get(key);
}
