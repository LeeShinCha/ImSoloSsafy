// 구현점 4: AI 익명 게시판
import { call, S } from './http';

export const boardApi = {
  boards: () => call<S['BoardOut'][]>('GET', '/boards'),
  posts: (q: { board?: string; q?: string; sort?: 'new' | 'hot'; before?: number }) =>
    call<S['PostSummary'][]>('GET', '/posts', undefined, q),
  post: (id: number) => call<S['PostDetail']>('GET', `/posts/${id}`),
  write: (body: S['PostIn']) => call<S['MyPostOut']>('POST', '/posts', body),
  edit: (id: number, title: string, body: string) => call<S['MyPostOut']>('PATCH', `/posts/${id}`, { title, body }),
  remove: (id: number) => call<void>('DELETE', `/posts/${id}`),
  comment: (postId: number, body: string, parent_id?: number) =>
    call<S['MyCommentOut']>('POST', `/posts/${postId}/comments`, { body, parent_id }),
  removeComment: (id: number) => call<void>('DELETE', `/comments/${id}`),
  like: (kind: 'posts' | 'comments', id: number, on: boolean) =>
    call<{ like_count: number }>(on ? 'POST' : 'DELETE', `/${kind}/${id}/like`),
  bookmark: (id: number, on: boolean) => call<void>(on ? 'POST' : 'DELETE', `/posts/${id}/bookmark`),
  vote: (id: number, option: number) => call<S['PollOut']>('POST', `/posts/${id}/poll/vote`, { option }),
  mute: (post_id: number, comment_id?: number) => call<void>('POST', '/board/mutes', { post_id, comment_id }),
  mutes: () => call<{ count: number; max: number }>('GET', '/board/mutes'),
  clearMutes: () => call<{ cleared: number }>('DELETE', '/board/mutes'),
  myPosts: () => call<S['MyPostOut'][]>('GET', '/me/board/posts'),
  myComments: () => call<S['MyCommentOut'][]>('GET', '/me/board/comments'),
  bookmarks: () => call<S['PostSummary'][]>('GET', '/me/board/bookmarks'),
  appeal: (moderation_id: number, body: string) => call<S['AppealOut']>('POST', '/appeals', { moderation_id, body }),
};

/** 검증 사유 코드 → 사용자 문구 (원문 조각은 서버가 돌려주지 않는다) */
export const REASON_TEXT: Record<string, string> = {
  PROFANITY: '욕설',
  INSULT: '모욕',
  APPEARANCE_ABUSE: '외모 비하',
  SEXUAL_HARASSMENT: '성적 표현',
  HATE_SPEECH: '혐오 표현',
  HARASSMENT: '괴롭힘',
  THREAT: '위협',
  TARGETED_ATTACK: '특정인 공격',
  PERSONAL_INFO: '연락처·개인정보',
  SPAM: '도배',
  NEEDS_REVIEW: '운영자 확인 필요',
};

export const reasonsText = (codes?: string[] | null) =>
  (codes ?? []).map(c => REASON_TEXT[c] ?? c).join(', ');
