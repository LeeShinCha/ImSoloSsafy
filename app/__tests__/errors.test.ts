/* eslint-env node */
import { ERROR_MESSAGES } from '../src/api/errors';

// 앱 코드에는 Node 타입이 없어서 테스트에서만 require로 읽는다
declare const __dirname: string;
const { readFileSync } = require('fs');

test('서버 오류 코드마다 화면 문구가 있다 (docs/error-codes.md)', () => {
  const doc = readFileSync(`${__dirname}/../../docs/error-codes.md`, 'utf8') as string;
  const codes = [...doc.matchAll(/^\| ([A-Z_]+) \|/gm)].map(m => m[1]);
  expect(codes.length).toBeGreaterThan(30);
  expect(codes.filter(code => !ERROR_MESSAGES[code])).toEqual([]);
});
