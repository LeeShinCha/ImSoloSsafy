import { ApiError } from '../../src/api/client';
import { summaryErrorMessages, voteResultView } from '../../src/api/cases';
import { pollDelay, shouldPoll, POLL_MAX_MS } from '../../src/community/ui/poll';

test('폴링 간격은 점점 늘고 상한이 있다', () => {
  expect(pollDelay(0)).toBe(2000);
  expect(pollDelay(1)).toBeGreaterThan(pollDelay(0));
  expect(pollDelay(50)).toBe(POLL_MAX_MS);
});

test('폴링 멈춤 조건: 질문이 도착했거나 끝났거나 실패하면 멈춘다', () => {
  expect(shouldPoll('RECEIVED')).toBe(true);
  expect(shouldPoll('ANALYZING')).toBe(true);
  expect(shouldPoll('READY')).toBe(true);
  expect(shouldPoll('QUESTIONING', null)).toBe(true); // 다음 질문 생성 중
  expect(shouldPoll('QUESTIONING', 3)).toBe(false); // 답할 질문이 왔다
  expect(shouldPoll('COMPLETED')).toBe(false);
  expect(shouldPoll('DEFERRED')).toBe(false);
  expect(shouldPoll('FAILED')).toBe(false);
  expect(shouldPoll('SAFETY_REDIRECT')).toBe(false);
});

test('투표 결과: 표본이 모자라면 숨기고, 충분하면 막대', () => {
  expect(voteResultView({ visible: false, final: false, min_sample: 10, options: [] })).toEqual({
    hidden: true, text: '10명 이상 참여하면 공개돼요',
  });
  const v = voteResultView({ visible: true, final: false, min_sample: 10, options: [{ choice: 'A_MORE', percent: 60 }] });
  expect(v.hidden).toBe(false);
  if (!v.hidden) expect(v.bars[0].percent).toBe(60);
});

test('공개 요약 422 사유를 쉬운 문구로 바꾼다', () => {
  const e = new ApiError(422, { code: 'PUBLIC_SUMMARY_UNSAFE', message: 's', reasons: ['DATE', 'PLACE', 'CLASS', 'CAMPUS', 'DATE'] } as never);
  const m = summaryErrorMessages(e);
  expect(m).toHaveLength(4);
  expect(m.join(' ')).toContain('날짜');
  expect(m.join(' ')).toContain('장소');
  expect(m.join(' ')).toContain('반');
  expect(m.join(' ')).toContain('캠퍼스');
  const mod = summaryErrorMessages(new ApiError(422, { code: 'MODERATION_BLOCKED', message: 'x', reason_codes: ['CONTACT'] } as never));
  expect(mod[0]).toContain('연락처');
  expect(summaryErrorMessages(new ApiError(422, { code: 'PUBLIC_SUMMARY_UNSAFE', message: 'x' }))[0]).toContain('일반적인 표현');
});
