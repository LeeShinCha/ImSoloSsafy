// 구현점 2: 친구 찾기·친구 소개·지금 친구 구함·친구 채팅
import { call, S } from './http';

export const friendsApi = {
  demoIntros: async (): Promise<S['IntroOut'][]> => [],
  demoFriends: async (): Promise<S['FriendCard'][]> => [],
  activities: () => call<S['ActivityOut'][]>('GET', '/activities'),
  tags: (activity?: string) => call<S['TagOut'][]>('GET', '/activity-tags', undefined, { activity }),
  proposeTag: (activity: string, name: string) => call<S['TagOut']>('POST', '/activity-tags', { activity, name }),

  me: () => call<S['MyFriendProfileOut']>('GET', '/friends/me'),
  saveMe: (body: S['MyProfileIn']) => call<S['MyFriendProfileOut']>('PUT', '/friends/me', body),
  publishListing: (body: S['FriendListingIn']) => call<S['MyFriendProfileOut']>('PUT', '/friends/me/listing', body),
  rerollAlias: () => call<S['AliasOut']>('POST', '/friends/me/alias'),
  participate: (open: boolean, ack = false) =>
    call<S['MyFriendProfileOut']>('POST', '/friends/me/participation', { open, ack_reveal_notice: ack }),
  visibility: (body: S['VisibilityIn']) => call<S['MyFriendProfileOut']>('POST', '/friends/me/visibility', body),

  search: (q: { activities?: string[]; campuses?: string[]; meet_mode?: string; time_slots?: string[]; sort?: 'recommended' | 'latest'; cursor?: string }) =>
    call<S['SearchOut']>('GET', '/friends/search', undefined, q),
  friends: () => call<S['FriendCard'][]>('GET', '/friends'),
  detail: (userId: string) => call<S['FriendDetailOut']>('GET', `/friends/${userId}`),
  unfriend: (userId: string) => call<void>('DELETE', `/friends/${userId}`),
  contact: (userId: string) => call<S['ContactOut']>('GET', `/friends/${userId}/contact`),

  requests: (box: 'inbox' | 'outbox') => call<S['RequestOut'][]>('GET', '/friends/requests', undefined, { box }),
  request: (to: string, activity: string, message?: string) =>
    call<S['RequestOut']>('POST', '/friends/requests', { to_user_id: to, activity, message }),
  respond: (id: number, action: 'accept' | 'decline' | 'cancel') =>
    call<S['RequestOut']>('POST', `/friends/requests/${id}/${action}`),

  messages: (userId: string, before?: number) =>
    call<S['FriendMessageOut'][]>('GET', `/friends/${userId}/messages`, undefined, { before }),
  send: (userId: string, body: string) => call<S['FriendMessageOut']>('POST', `/friends/${userId}/messages`, { body }),
  read: (userId: string) => call<unknown>('POST', `/friends/${userId}/messages/read`, {}),
  reveal: (userId: string) => call<S['RevealOut']>('GET', `/friends/${userId}/reveal`),
  agreeReveal: (userId: string) => call<S['RevealOut']>('POST', `/friends/${userId}/reveal`),

  writeIntro: (userId: string, body: S['IntroCreateIn']) => call<S['IntroOut']>('POST', `/friends/${userId}/intros`, body),
  intros: (purpose?: string) => call<S['IntroOut'][]>('GET', '/intros', undefined, { purpose }),
  myIntros: (role: 'author' | 'subject') => call<S['IntroOut'][]>('GET', '/intros/mine', undefined, { role }),
  decideRevision: (id: number, rev: number, action: 'approve' | 'request-changes' | 'reject', note?: string) =>
    call<S['IntroOut']>('POST', `/intros/${id}/revisions/${rev}/${action}`, note ? { note } : {}),
  reviseIntro: (id: number, body: S['IntroContentIn']) => call<S['IntroOut']>('PATCH', `/intros/${id}`, body),
  hideIntro: (id: number) => call<S['IntroOut']>('POST', `/intros/${id}/hide`),
  withdrawIntro: (id: number) => call<S['IntroOut']>('POST', `/intros/${id}/withdraw`),
  connections: (box: 'inbox' | 'outbox') => call<S['ConnectionOut'][]>('GET', '/connections', undefined, { box }),
  respondConnection: (id: number, action: 'accept' | 'decline' | 'cancel') =>
    call<S['ConnectionOut']>('POST', `/connections/${id}/${action}`),
  connect: (introId: number, message?: string) =>
    call<S['ConnectionOut']>('POST', `/intros/${introId}/connections`, { message }),

  gatherings: (activity?: string) => call<S['GatheringOut'][]>('GET', '/gatherings', undefined, { activity }),
  gathering: (id: number) => call<S['GatheringDetailOut']>('GET', `/gatherings/${id}`),
  createGathering: (body: S['GatheringIn']) => call<S['GatheringDetailOut']>('POST', '/gatherings', body),
  apply: (id: number, message?: string) => call<S['GatheringDetailOut']>('POST', `/gatherings/${id}/apply`, { message }),
  withdraw: (id: number) => call<S['GatheringDetailOut']>('POST', `/gatherings/${id}/withdraw`),
  decideApplicant: (id: number, userId: string, action: 'confirm' | 'decline') =>
    call<S['GatheringDetailOut']>('POST', `/gatherings/${id}/applications/${userId}/${action}`),
};

export const safetyApi = {
  block: (userId: string) => call<void>('POST', '/blocks', { user_id: userId }),
  report: (target_type: string, target_id: string, reason: string, detail?: string) =>
    call<S['ReportOut']>('POST', '/reports', { target_type, target_id, reason, detail }),
};
