// 그려야 할 그림의 이름과 설명을 한 줄씩 적는다: node web/preview/art-list.mjs
import { WORKS } from '../src/lovetest/works.js';

for (const work of Object.values(WORKS)) {
  for (const art of [work.cover, ...work.scenes.map(s => s.art), ...Object.values(work.results).map(r => r.art)]) {
    console.log(`${art.name}\t${art.alt}`);
  }
}
