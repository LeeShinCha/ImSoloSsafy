import { ApiError } from '../../src/api/client';
import { messageFor } from '../../src/api/errors';

test('구현점 2·3·4 오류 코드도 쉬운 문구로 바뀐다', () => {
  expect(messageFor('CASE_LIMIT')).toContain('2건');
  expect(new ApiError(429, { code: 'CASE_LIMIT', message: 'x' }).message).toBe(messageFor('CASE_LIMIT'));
  expect(new ApiError(409, { code: 'ALREADY_VOTED', message: 'x' }).message).toBe('이미 투표했어요.');
  expect(new ApiError(409, { code: 'CASE_VOTE_CLOSED', message: 'x' }).message).toBe('투표가 마감됐어요.');
  expect(messageFor('FRIEND_REQUEST_COOLDOWN')).not.toBe(messageFor('INTERNAL_ERROR'));
});
