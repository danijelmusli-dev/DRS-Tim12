import { useEffect } from 'react';
import { useOnSocketConnect, useSocketEvent } from '../../realtime';
import { useAuth } from '../auth/useAuth';
import { applyCount, bindOwner, loadUnreadCount, wasRequestedRecently } from './unreadStore';

/** Ties the store to the logged-in user: empties it on logout or another account. Safe to call from several places. */
export function useBindUnreadOwner(): void {
  const { user } = useAuth();
  const userId = user?.id ?? null;
  useEffect(() => {
    bindOwner(userId);
  }, [userId]);
}

/**
 * Keeps the counter fresh: loads it over REST (independent of the socket), follows `notification.created` and loads
 * again after a reconnect, because missed events are not replayed. Used by the bell, which is always mounted.
 */
export function useUnreadSync(): void {
  const { user } = useAuth();
  const userId = user?.id ?? null;
  useBindUnreadOwner();

  useEffect(() => {
    if (userId !== null) void loadUnreadCount();
  }, [userId]);

  useSocketEvent('notification.created', (payload) => {
    applyCount((payload as { unread_count?: unknown } | null)?.unread_count);
  });

  useOnSocketConnect(() => {
    // The first connect usually follows the first load within moments; that load already has the count.
    if (userId !== null && !wasRequestedRecently()) void loadUnreadCount();
  });
}
