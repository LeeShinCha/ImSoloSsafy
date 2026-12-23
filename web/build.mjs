// web/dist 를 만든다: src/main.js + app/src 의 문구·캐릭터 자료 → app.js, app.css, 그림. Node 없는 팀원도 쓰도록 dist는 저장소에 둔다.
import { build } from 'esbuild';
import { fileURLToPath } from 'node:url';
import { copyFileSync, mkdirSync, readdirSync, readFileSync, rmSync } from 'node:fs';

const here = fileURLToPath(new URL('.', import.meta.url));
rmSync(`${here}dist`, { recursive: true, force: true });
mkdirSync(`${here}dist`, { recursive: true });
const module_ = name => `${here}node_modules/${name}`;
const web = name => `${here}src/community/${name}`;

// 구현점 2·3·4의 앱 화면은 고치지 않는다. 묶을 때만 정해진 색을 테마 색으로 바꾼다.
const THEME = {
  '#3B5BDB': 'var(--button-fill)',
  '#1F2328': 'var(--ink)',
  '#656D76': 'var(--muted)',
  '#E5E7EB': 'var(--frame)',
  '#FFFFFF': 'var(--paper)',
  '#F1F3F5': 'var(--lavender)',
  '#EEF1FB': 'var(--wash)',
  '#C92A2A': 'var(--danger)',
  '#E67700': 'var(--warn)',
  '#fff': 'var(--button-text)',
};
const communityScreens = {
  name: 'community-screens',
  setup(b) {
    b.onResolve({ filter: /^\.\.?\/(\.\.\/)?config$/ }, a => (a.importer.replaceAll('\\','/').includes('/app/src/') ? { path: web('config.js') } : undefined));
    // 웹에서는 싸개팅 메뉴만 따로 구성하고, 각 탭의 본문과 이동은 팀원 구현을 그대로 쓴다.
    b.onResolve({ filter: /\/screens\/friends\/FriendHome$/ }, a =>
      a.importer.endsWith('Section.tsx') ? { path: web('FriendHome.jsx') } : undefined);
    // AI 결과 화면(구현점 3)은 그대로 두고, 그 위에 판정단 말풍선을 얹은 화면으로 바꿔 끼운다
    b.onResolve({ filter: /\/screens\/cases\/CaseResult$/ }, a => (a.importer.endsWith('Section.tsx') ? { path: web('CaseResultWithJudge.jsx') } : undefined));
    b.onLoad({ filter: /[\\/]app[\\/]src[\\/](community|screens[\\/](friends|cases|board))[\\/].*\.tsx?$/ }, a => ({
      contents: readFileSync(a.path, 'utf8').replace(/#[0-9A-Fa-f]{3,8}\b/g, color => THEME[color] ?? color)
        .replace(/function (SearchTab|IntrosTab|FriendsTab|InboxTab|GatheringsTab)\(\)/g,
          (match, name) => a.path.endsWith('FriendHome.tsx') ? `export function ${name}()` : match)
        .replace("title: { fontSize: 17", "title: { color: 'var(--ink)', fontSize: 17"), // 뒤로 옆 제목: 어두운 테마에서도 보이게
      loader: a.path.endsWith('x') ? 'tsx' : 'ts',
    }));
  },
};

await build({
  entryPoints: [`${here}src/main.js`],
  bundle: true,
  format: 'esm',
  target: 'es2020',
  minify: true,
  outdir: `${here}dist`,
  entryNames: 'app',
  assetNames: 'assets/[name]-[hash]',
  chunkNames: 'assets/[name]-[hash]',
  publicPath: '/web/',
  splitting: true, // 팀원 화면(React)은 그 메뉴를 열 때만 받는다
  jsx: 'automatic',
  tsconfigRaw: {},
  define: { __DEV__: 'false', 'process.env.NODE_ENV': '"production"' },
  plugins: [communityScreens],
  alias: {
    react: module_('react'),
    'react-dom': module_('react-dom'),
    'openapi-fetch': module_('openapi-fetch'),
    'react-native': web('react-native.js'),
    'react-native-image-picker': web('picker.js'),
  },
  external: ['assets/*'], // CSS 의 url(assets/…)는 dist/assets 를 그대로 가리킨다
  loader: { '.webp': 'empty', '.png': 'file', '.gif': 'file' }, // 앱 전용 로판 초상은 웹 번들에 넣지 않는다.
  logLevel: 'info',
});
copyFileSync(`${here}index.html`, `${here}dist/index.html`);
mkdirSync(`${here}dist/assets`, { recursive: true });
// 로컬에서도 외부 폰트 서버 없이 같은 한글 글꼴과 라이선스를 제공한다.
for (const [source, filename] of [
  ['pretendard/dist/web/variable/woff2/PretendardVariable.woff2', 'pretendard.woff2'],
  ['pretendard/dist/LICENSE.txt', 'pretendard-license.txt'],
  ['@fontsource/gowun-batang/files/gowun-batang-korean-700-normal.woff2', 'gowun-batang.woff2'],
  ['@fontsource/gowun-batang/LICENSE', 'gowun-batang-license.txt'],
]) copyFileSync(module_(source), `${here}dist/assets/${filename}`);
for (const asset of readdirSync(`${here}assets`)) {
  copyFileSync(`${here}assets/${asset}`, `${here}dist/assets/${asset}`);
}
