// 장면 그림의 이름을 한곳에서 정한다. 그림은 ../scene-art/ 에서 코드로 그린 움직이는 SVG다.
//   표지 <id>-00 · 장면 <id>-01 … · 결과 <id>-r1 …
// src 는 움직이는 그림, still 은 멈춘 그림. 둘 다 처음 쓸 때 만들어진다.
import { sceneUrl } from '../scene-art/index.js';
import { stageOf } from './motion.js';

/** alt 는 그 장면에 무엇이 보여야 하는지 적는다. 그림을 그릴 때도 이 글을 기준으로 삼는다. */
export function picture(id, number, alt, focus = '50% 40%') {
  const name = `${id}-${typeof number === 'number' ? String(number).padStart(2, '0') : number}`;
  return {
    name,
    alt,
    focus,
    stage: stageOf(id, number === 0 ? 'cover' : typeof number === 'number' ? number - 1 : number),
    moving: true,
    get src() { return sceneUrl(name) || 'missing'; }, // 아직 없는 그림은 궁궐 안 그림으로 대신한다 (scene.js)
    get still() { return sceneUrl(name, 'still') || 'missing'; },
  };
}
