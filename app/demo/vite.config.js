import path from 'node:path';

const here = import.meta.dirname;
const stub = name => path.join(here, 'stubs', name);
const pkg = name => path.join(here, 'node_modules', name);

export default {
  define: { __DEV__: 'false', 'process.env.NODE_ENV': '"production"' },
  esbuild: { jsx: 'automatic' },
  plugins: [
    {
      // 앱 코드의 require('그림')은 Metro만 처리한다. 브라우저용으로 묶을 때는 import로 바꿔 dist/assets로 내보낸다.
      name: 'demo-require-assets',
      enforce: 'pre',
      transform(code, id) {
        if (!id.includes('/app/src/') && !id.endsWith('/app/App.tsx')) {
          return null;
        }
        const imports = [];
        const out = code.replace(/require\((['"])([^'"]+\.(?:png|jpe?g|webp|gif))\1\)/g, (_, quote, file) => {
          const name = `__demoAsset${imports.length}`;
          imports.push(`import ${name} from ${quote}${file}${quote};`);
          return name;
        });
        return imports.length ? `${imports.join('\n')}\n${out}` : null;
      },
    },
    {
      name: 'demo-api-origin',
      enforce: 'pre',
      resolveId: (id, from) => (/^\.\.?\/config$/.test(id) && from?.includes('/app/src/') ? stub('config.js') : null),
    },
  ],
  resolve: {
    alias: [
      { find: /^react-native$/, replacement: pkg('react-native-web') },
      { find: 'react-native-keychain', replacement: stub('keychain.js') },
      { find: 'react-native-image-picker', replacement: stub('picker.js') },
      { find: 'react-native-safe-area-context', replacement: stub('safe-area.jsx') },
      { find: /^react(\/.*)?$/, replacement: pkg('react') + '$1' },
      { find: /^react-dom(\/.*)?$/, replacement: pkg('react-dom') + '$1' },
      { find: 'openapi-fetch', replacement: pkg('openapi-fetch') },
    ],
  },
  build: {
    chunkSizeWarningLimit: 1000,
    modulePreload: false,
    rollupOptions: { output: { entryFileNames: 'app.js', inlineDynamicImports: true } },
  },
};
