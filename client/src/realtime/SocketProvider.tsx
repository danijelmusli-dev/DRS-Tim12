import { useEffect, useMemo, type PropsWithChildren } from 'react';
import { getRuntimeConfig } from '../app/config';
import { getToken } from '../features/auth/tokenStorage';
import { useAuth } from '../features/auth/useAuth';
import { NotificationToasts } from './NotificationToasts';
import { SocketClient } from './SocketClient';
import { SocketContext } from './SocketContext';

/**
 * One Socket.IO connection per browser tab, only while a user is logged in. It is closed on logout and replaced when
 * the user changes, so nothing of a previous account reaches the next one. Also shows the notification toasts.
 */
export function SocketProvider({ children }: PropsWithChildren) {
  const { user, refreshUser } = useAuth();
  const userId = user?.id ?? null;

  // A new client for every user (`refreshUser` is stable, so it does not cause a new one); it does not connect until the effect below opens it.
  const client = useMemo(
    () =>
      userId === null
        ? null
        : new SocketClient({
            url: getRuntimeConfig().SOCKET_URL,
            getToken,
            verifySession: refreshUser,
          }),
    [userId, refreshUser],
  );

  useEffect(() => {
    client?.open();
    return () => client?.close();
  }, [client]);

  return (
    <SocketContext value={client}>
      {children}
      {/* Keyed by user: toasts of one account are never shown to the next. */}
      {client && <NotificationToasts key={userId} />}
    </SocketContext>
  );
}
