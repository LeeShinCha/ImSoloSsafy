import path from 'node:path';

const here = import.meta.dirname;
const stub = name => path.join(here, 'stubs', name);
const pkg = name => path.join(here, 'node_modules', name);

export default {
  define: { __DEV__: 'false', 'process.env.NODE_ENV': '"production"' },
  esbuild: { jsx: 'automatic' },
  plugins: [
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
