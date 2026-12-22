import { applyCount, beginRequest } from './unreadStore';
import { markAllNotificationsRead, markNotificationRead } from './notificationsApi';

/** PATCH one notification; the answer's count goes to the shared store (a late answer cannot beat a newer one). */
export async function markRead(id: number) {
  const ticket = beginRequest();
  const result = await markNotificationRead(id);
  applyCount(result.unreadCount, ticket);
  return result;
}

export async function markAllRead() {
  const ticket = beginRequest();
  const result = await markAllNotificationsRead();
  applyCount(result.unreadCount, ticket);
  return result;
}
