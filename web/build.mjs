// web/dist 를 만든다: src/main.js + app/src 의 문구·캐릭터 자료 → app.js, app.css, 그림. Node 없는 팀원도 쓰도록 dist는 저장소에 둔다.
import { build } from 'esbuild';
import { copyFileSync, existsSync, mkdirSync, rmSync } from 'node:fs';

const here = new URL('.', import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, '$1');
rmSync(`${here}dist`, { recursive: true, force: true });
mkdirSync(`${here}dist`, { recursive: true });
await build({
  entryPoints: [`${here}src/main.js`],
  bundle: true,
  format: 'esm',
  target: 'es2020',
  minify: true,
  outdir: `${here}dist`,
  entryNames: 'app',
  assetNames: 'assets/[name]-[hash]',
  loader: { '.webp': 'file', '.png': 'file' },
  external: ['react-native', 'assets/*'], // react-native: 타입 import만 있음. assets/*: 배경 그림은 아래에서 그대로 복사
  logLevel: 'info',
});
copyFileSync(`${here}index.html`, `${here}dist/index.html`);
// 웹 시안의 배경 그림 (없으면 같은 색 배경으로 보인다)
mkdirSync(`${here}dist/assets`, { recursive: true });
for (const name of ['hero.webp', 'portal.webp']) {
  if (existsSync(`${here}assets/${name}`)) {
    copyFileSync(`${here}assets/${name}`, `${here}dist/assets/${name}`);
  } else {
    console.warn(`배경 그림 없음: web/assets/${name}`);
  }
}
