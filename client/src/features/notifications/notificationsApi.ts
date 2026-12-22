import { apiClient } from '../../app/api';
import { ApiError, UNKNOWN_MESSAGE } from '../../app/api/errors';
import type { Envelope, PageMeta } from '../../app/api/types';
import type { NotificationItem } from '../../realtime';

const NOTIFICATIONS_PATH = '/notifications';
export const PAGE_SIZE = 10;

export interface NotificationsPage {
  items: NotificationItem[];
  meta: PageMeta;
  /** Total unread of the user, not only on this page. */
  unreadCount: number;
}

export interface ListParams {
  page: number;
  unreadOnly: boolean;
}

interface ListResponse {
  data: NotificationItem[];
  meta: PageMeta & { unread_count: number };
}

/** The list comes from the network: an item without an id or a text message is dropped instead of breaking the page. */
function isNotification(value: unknown): value is NotificationItem {
  const item = value as Partial<NotificationItem> | null;
  return typeof item?.id === 'number' && typeof item.message === 'string';
}

export async function fetchNotifications({
  page,
  unreadOnly,
}: ListParams): Promise<NotificationsPage> {
  const response = await apiClient.get<ListResponse>(NOTIFICATIONS_PATH, {
    params: { page, per_page: PAGE_SIZE, unread_only: unreadOnly },
  });
  const { data, meta } = response.data;
  if (!Array.isArray(data) || typeof meta?.pages !== 'number') {
    throw new ApiError(null, 'UNKNOWN', UNKNOWN_MESSAGE);
  }
  return { items: data.filter(isNotification), meta, unreadCount: meta.unread_count };
}

export async function fetchUnreadCount(): Promise<number> {
  const response = await apiClient.get<Envelope<{ unread_count: number }>>(
    `${NOTIFICATIONS_PATH}/unread-count`,
  );
  return response.data.data.unread_count;
}

export interface MarkReadResult {
  notification: NotificationItem;
  unreadCount: number;
}

export async function markNotificationRead(id: number): Promise<MarkReadResult> {
  const response = await apiClient.patch<
    Envelope<NotificationItem> & { meta: { unread_count: number } }
  >(`${NOTIFICATIONS_PATH}/${id}/read`);
  return { notification: response.data.data, unreadCount: response.data.meta.unread_count };
}

export async function markAllNotificationsRead(): Promise<{
  updated: number;
  unreadCount: number;
}> {
  const response = await apiClient.patch<Envelope<{ updated: number; unread_count: number }>>(
    `${NOTIFICATIONS_PATH}/read-all`,
  );
  const { updated, unread_count } = response.data.data;
  return { updated, unreadCount: unread_count };
}
