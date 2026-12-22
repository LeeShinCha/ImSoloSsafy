// app/demo/vite.config.js 를 그대로 쓰고, 우리 쪽에서 필요한 것만 덧붙인다. build.py 가 임시 작업 폴더의 app/demo 에서 부른다.
import { readFileSync } from 'node:fs';
import path from 'node:path';

import base from '../app/demo/vite.config.js';

const ALERT = '/react-native-web/dist/exports/Alert/index.js';
let alertReplaced = false;

export default {
  ...base,
  // app/tsconfig.json 이 상속하는 @react-native/typescript-config 는 app/node_modules 에만 있다.
  // 앱 의존성을 통째로 설치하지 않도록 tsconfig 를 읽지 않게 한다 (문자열로 주면 파일을 찾지 않는다).
  esbuild: { ...base.esbuild, tsconfigRaw: '{}' },
  plugins: [
    ...base.plugins,
    {
      // react-native-web 의 Alert 는 빈 함수라 확인 창이 뜨지 않는다. 브라우저용 확인 창으로 바꾼다.
      name: 'demo-cases-alert',
      enforce: 'pre',
      load(id) {
        if (!id.split('?')[0].replaceAll('\\', '/').endsWith(ALERT)) {
          return null;
        }
        alertReplaced = true;
        return readFileSync(path.join(import.meta.dirname, 'alert.js'), 'utf8');
      },
      buildEnd(error) {
        if (!error && !alertReplaced) {
          this.error('react-native-web 의 Alert 를 찾지 못해 확인 창을 바꾸지 못했어요.');
        }
      },
    },
  ],
};
