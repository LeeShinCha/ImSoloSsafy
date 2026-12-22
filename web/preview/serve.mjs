// 연애테스트 틀을 로그인·서버 없이 본다: node web/preview/serve.mjs → http://127.0.0.1:8031/web/preview/
import { context } from 'esbuild';
import { fileURLToPath } from 'node:url';

const web = fileURLToPath(new URL('..', import.meta.url));
const ctx = await context({
  entryPoints: [`${web}preview/main.js`],
  bundle: true,
  format: 'esm',
  outdir: web.slice(0, -1), // CSS 의 url(assets/…)가 제품과 같은 /web/assets/ 를 가리키게
  entryNames: 'preview-[name]',
  write: false,
  logLevel: 'error',
  tsconfigRaw: {},
  external: ['assets/*'],
  loader: { '.webp': 'empty', '.png': 'empty' },
});
// 저장소 뿌리를 열어 실제 주소(/web/assets/…)와 같게 맞춘다
await ctx.serve({ host: '127.0.0.1', port: 8031, servedir: fileURLToPath(new URL('../..', import.meta.url)) });
console.log('http://127.0.0.1:8031/web/preview/');
