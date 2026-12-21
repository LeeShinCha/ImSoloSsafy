import { PRIVACY_POLICY, privacyBlocks } from '../src/content/privacy';

// 앱 tsconfig에는 Node 타입이 없어 jest(Node)에서만 쓰는 것을 직접 적는다
declare const require: (name: string) => any;
declare const __dirname: string;
const { readFileSync } = require('fs');
const { join } = require('path');

test('처리방침 화면 글은 docs/policies/privacy-policy.md 와 같다', () => {
  const md = readFileSync(join(__dirname, '../../docs/policies/privacy-policy.md'), 'utf8');
  expect(PRIVACY_POLICY).toBe(md);
});

test('추천에 앱 안 활동 응답을 참고한다는 문장이 있다', () => {
  expect(PRIVACY_POLICY).toContain('앱 안 활동 응답(오늘의 질문, 밸런스 게임 등)을 추천에 참고할 수 있어요');
  const blocks = privacyBlocks();
  expect(blocks[0]).toEqual({ kind: 'h1', text: '나는 쏠로싸피 개인정보 처리방침 (초안)' });
  expect(blocks.some(b => b.text.startsWith('초안'))).toBe(false); // 맨 위 안내(>)는 화면에 안 보인다
});
