// 알림 종류 → 화면 문구와 갈 곳. 종류는 backend/notifications/services.py 의 PUSH_TEXT 와 맞춘다.
// 상대 이름·내용은 넣지 않는다.
import type { Tab } from '../nav';

type Target = [title: string, tab: Tab | null];

// Map 이라서 'toString' 같은 값이 와도 모르는 종류로 처리된다
const TARGETS = new Map<string, Target>([
  ['MATCHED', ['새 매칭이 있어요', 'matches']],
  ['CRUSH_MATCHED', ['짝사랑이 이루어졌어요', 'matches']],
  ['CONTACT_SHARED', ['연락 수단이 도착했어요', 'matches']],
  ['REPORT_READY', ['궁합 리포트가 준비됐어요', 'matches']],
  ['SANCTIONED', ['이용 제한 안내', 'me']],
  ['APPEAL_DECIDED', ['이의 제기 결과 안내', 'me']],
  ['SERVICE_ENDING', ['서비스 종료 안내', 'home']],
  ['FRIEND_REQUESTED', ['친구 신청이 왔어요', 'friends']],
  ['FRIEND_ACCEPTED', ['친구가 됐어요', 'friends']],
  ['FRIEND_CHAT', ['새 메시지가 있어요', 'friends']],
  ['FRIEND_REVEALED', ['실명이 공개됐어요', 'friends']],
  ['INTRO_APPROVAL', ['친구 소개 승인 요청', 'friends']],
  ['INTRO_APPROVED', ['친구 소개가 승인됐어요', 'friends']],
  ['INTRO_CHANGES_REQUESTED', ['친구 소개 수정 요청', 'friends']],
  ['INTRO_REJECTED', ['친구 소개가 거절됐어요', 'friends']],
  ['INTRO_CONNECTION', ['소개 연결 요청이 왔어요', 'friends']],
  ['GATHERING_APPLIED', ['모집에 신청이 왔어요', 'friends']],
  ['GATHERING_CONFIRMED', ['모집 참여가 확정됐어요', 'friends']],
  ['GATHERING_DECLINED', ['모집 신청 결과 안내', 'friends']],
  ['GATHERING_CANCELLED', ['모집이 취소됐어요', 'friends']],
  ['CASE_SAFETY_ALERT', ['안전 확인이 필요한 사연', null]], // 운영자용: 앱에는 갈 곳이 없다
  ['CASE_PUBLIC_REVIEWED', ['공개 신청 검토가 끝났어요', 'cases']],
  ['CASE_QUESTION_READY', ['사연에 확인할 내용이 있어요', 'cases']],
  ['CASE_RESULT_READY', ['사연에 확인할 내용이 있어요', 'cases']],
  ['MODERATION_RESULT', ['글 검토 결과 안내', 'board']],
  ['COMMENT_REPLY', ['내 댓글에 답글이 달렸어요', 'board']],
  ['POST_COMMENT', ['내 글에 댓글이 달렸어요', 'board']],
]);

/** matchId 가 있으면 매칭 탭을 연 뒤 상세까지 간다. */
export function targetOf(kind: string, refId: string | null) {
  const [title, tab] = TARGETS.get(kind) ?? ['새로운 알림이 있어요', null];
  const id = tab === 'matches' && /^[1-9]\d*$/.test(refId ?? '') ? Number(refId) : null;
  return { title, tab, matchId: id !== null && Number.isSafeInteger(id) ? id : null };
}
