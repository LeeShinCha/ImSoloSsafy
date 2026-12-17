// 토큰 보관. 기본은 메모리이고, 앱 시작 시 setTokenStore로 보안 저장소(react-native-keychain 등)를 끼운다.
export type TokenPair = { access: string; refresh: string };

export interface TokenStore {
  get(): Promise<TokenPair | null>;
  set(pair: TokenPair): Promise<void>;
  clear(): Promise<void>;
}

class MemoryStore implements TokenStore {
  private pair: TokenPair | null = null;
  async get() {
    return this.pair;
  }
  async set(pair: TokenPair) {
    this.pair = pair;
  }
  async clear() {
    this.pair = null;
  }
}

let store: TokenStore = new MemoryStore();

export const tokens = {
  use(next: TokenStore) {
    store = next;
  },
  get: () => store.get(),
  set: (pair: TokenPair) => store.set(pair),
  clear: () => store.clear(),
};
