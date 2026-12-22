// app/demo/vite.config.js 를 그대로 쓰고, 우리 쪽에서 필요한 것만 덧붙인다. build.py 가 임시 작업 폴더의 app/demo 에서 부른다.
import base from '../app/demo/vite.config.js';

export default {
  ...base,
  // app/tsconfig.json 이 상속하는 @react-native/typescript-config 는 app/node_modules 에만 있다.
  // 앱 의존성을 통째로 설치하지 않도록 tsconfig 를 읽지 않게 한다 (문자열로 주면 파일을 찾지 않는다).
  esbuild: { ...base.esbuild, tsconfigRaw: '{}' },
};
