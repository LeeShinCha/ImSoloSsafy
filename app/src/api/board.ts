// 구현점 4: AI 익명 게시판
import { call, callForm, S } from './http';

export type PickedImage = { uri: string; type?: string; fileName?: string };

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
  commentMedia: (id: number, body: string, image: PickedImage, parent?: number) => {
    const form = new FormData();
    if (body) form.append('body', body);
    if (parent) form.append('parent_id', String(parent));
    form.append('image', { uri: image.uri, name: image.fileName ?? 'image', type: image.type } as unknown as Blob);
    return callForm<S['MyCommentOut']>('POST', `/posts/${id}/comments/media`, form);
  },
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
  /** 올리기 전 미리 보기 (규칙만, 기록 없음). 사유 코드만 돌려준다 */
  precheck: (text: string) => call<S['PrecheckOut']>('POST', '/board/precheck', { text }),
  appeal: (moderation_id: number, body: string) => call<S['BoardAppealOut']>('POST', '/board/appeals', { moderation_id, body }),
  /** 이미지 1장 올리기·바꾸기 (JPG·PNG·WEBP, 5MB). 서버가 위치정보를 지우고 AI 검증 뒤 공개한다. */
  uploadImage: (postId: number, img: PickedImage) => {
    const form = new FormData();
    form.append('image', { uri: img.uri, type: img.type ?? 'image/jpeg', name: img.fileName ?? 'image.jpg' } as unknown as Blob);
    return callForm<S['MyPostOut']>('POST', `/posts/${postId}/image`, form);
  },
  removeImage: (postId: number) => call<void>('DELETE', `/posts/${postId}/image`),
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
  SEXUAL_CONTENT: '선정적인 이미지',
  GRAPHIC_CONTENT: '잔인한 이미지',
  VIOLENT_CONTENT: '폭력적인 이미지',
  SELF_HARM: '자해 관련',
  SELF_HARM_RISK: '자해 위험',
  PERSON_PHOTO: '사람 얼굴 사진',
  PRIVATE_CAPTURE: '대화·개인 기록 캡처',
};

export const reasonsText = (codes?: string[] | null) =>
  (codes ?? []).map(c => REASON_TEXT[c] ?? c).join(', ');
