// 로그인 토큰을 Android Keystore로 암호화해 보관한다. 앱을 껐다 켜도 로그인이 유지된다.
import * as Keychain from 'react-native-keychain';

import type { TokenPair, TokenStore } from './tokens';

const SERVICE = 'iamsolossafy.tokens';

export const secureStore: TokenStore = {
  async get() {
    try {
      const saved = await Keychain.getGenericPassword({ service: SERVICE });
      return saved ? (JSON.parse(saved.password) as TokenPair) : null;
    } catch {
      return null; // 기기 잠금 변경 등으로 풀 수 없으면 다시 로그인한다
    }
  },
  async set(pair) {
    await Keychain.setGenericPassword('token', JSON.stringify(pair), { service: SERVICE });
  },
  async clear() {
    await Keychain.resetGenericPassword({ service: SERVICE });
  },
};
