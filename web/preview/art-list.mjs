// 그려야 할 그림의 이름과 설명을 한 줄씩 적는다: node web/preview/art-list.mjs
import { FRONT_IDEAS } from '../src/lovetest/motion.js';
import { WORKS } from '../src/lovetest/works.js';

for (const work of Object.values(WORKS)) {
  for (const art of [work.cover, ...work.scenes.map(s => s.art), ...Object.values(work.results).map(r => r.art)]) {
    console.log(`${art.src.split('/').pop()}\t${art.alt}`);
  }
}

console.log('# 아래는 선택. 앞쪽에 따로 겹치는 그림이며 없어도 된다. 넣으면 art.js 의 FRONT 에 이름(-front.webp 앞부분)을 적는다');
for (const [name, about] of Object.entries(FRONT_IDEAS)) console.log(`${name}-front.webp\t${about}`);
