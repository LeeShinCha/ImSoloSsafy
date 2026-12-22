import { api, unwrap, type Schemas } from './client';

export type AppNotification = Schemas['NotificationOut'];

/** 최근 50개까지 온다. */
export const NOTIFICATION_LIMIT = 50;
export const listNotifications = () => unwrap(api.GET('/api/v1/notifications'));
/** ids 가 null 이면 전부 읽음. */
export const markRead = (ids: number[] | null) =>
  unwrap(api.POST('/api/v1/notifications/read', { body: { ids } }));
