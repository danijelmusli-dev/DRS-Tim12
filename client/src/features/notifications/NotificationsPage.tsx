import { useCallback, useEffect, useRef, useState } from 'react';
import { ApiError, UNKNOWN_MESSAGE } from '../../app/api/errors';
import { ErrorMessage, Pagination, Spinner } from '../../shared/components';
import { useOnSocketConnect, useSocketEvent, type NotificationItem } from '../../realtime';
import { useAuth } from '../auth/useAuth';
import { markAllRead, markRead } from './notificationActions';
import { fetchNotifications, type NotificationsPage as Loaded } from './notificationsApi';
import { NotificationListItem } from './NotificationListItem';
import {
  RECENT_REQUEST_MS,
  applyCount,
  beginRequest,
  isCurrent,
  useUnreadCount,
} from './unreadStore';
import { useBindUnreadOwner } from './useUnreadSync';
import './notifications.css';

const NOT_FOUND_MESSAGE = 'Obaveštenje više ne postoji. Lista je osvežena.';
const NOT_FOUND_STATUS = 404;

function errorMessage(error: unknown): string {
  return error instanceof ApiError ? error.message : UNKNOWN_MESSAGE;
}

/** Keyed by the user, so nothing of one account is kept for the next. */
export function NotificationsPage() {
  const { user } = useAuth();
  return <NotificationsList key={user?.id ?? 'none'} />;
}

function NotificationsList() {
  useBindUnreadOwner();
  const [page, setPage] = useState(1);
  const [unreadOnly, setUnreadOnly] = useState(false);
  const [loaded, setLoaded] = useState<Loaded | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [busyIds, setBusyIds] = useState<ReadonlySet<number>>(new Set());
  const [markingAll, setMarkingAll] = useState(false);
  // Only the newest list request may change the screen; an older answer (other page or filter) is dropped.
  const latestRequest = useRef(0);
  const lastListLoadAt = useRef(0);
  const unread = useUnreadCount();
  const mounted = useRef(false);
  const query = useRef({ page, unreadOnly });
  useEffect(() => {
    query.current = { page, unreadOnly };
  });

  const load = useCallback((params: { page: number; unreadOnly: boolean }): Promise<void> => {
    latestRequest.current += 1;
    lastListLoadAt.current = Date.now();
    const requestId = latestRequest.current;
    const ticket = beginRequest();
    const isStale = () => !mounted.current || requestId !== latestRequest.current;
    return fetchNotifications(params).then(
      (result) => {
        if (isStale() || !isCurrent(ticket)) return;
        applyCount(result.unreadCount, ticket);
        if (result.items.length === 0 && params.page > 1 && params.page > result.meta.pages) {
          // The last item of the last page was removed: go back, never "page 3 of 2".
          setLoading(true);
          setPage(Math.max(1, result.meta.pages));
          return;
        }
        setLoaded(result);
        setLoadError(null);
        setLoading(false);
      },
      (error: unknown) => {
        if (isStale()) return;
        setLoadError(errorMessage(error));
        setLoading(false);
      },
    );
  }, []);

  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);

  useEffect(() => {
    void load({ page, unreadOnly });
  }, [load, page, unreadOnly]);

  const reload = useCallback(() => load(query.current), [load]);

  useSocketEvent('notification.created', () => {
    void reload();
  });
  useOnSocketConnect(() => {
    // Per consumer: the bell's own reload must not make the page skip its own.
    if (Date.now() - lastListLoadAt.current >= RECENT_REQUEST_MS) void reload();
  });

  const setBusy = (id: number, busy: boolean) =>
    setBusyIds((current) => {
      const next = new Set(current);
      if (busy) next.add(id);
      else next.delete(id);
      return next;
    });

  const handleMarkRead = async (id: number) => {
    setActionError(null);
    setBusy(id, true);
    try {
      await markRead(id);
    } catch (error) {
      if (mounted.current) {
        setActionError(
          error instanceof ApiError && error.status === NOT_FOUND_STATUS
            ? NOT_FOUND_MESSAGE
            : errorMessage(error),
        );
      }
    } finally {
      if (mounted.current) setBusy(id, false);
    }
    if (mounted.current) await reload();
  };

  const handleMarkAll = async () => {
    setActionError(null);
    setMarkingAll(true);
    try {
      await markAllRead();
    } catch (error) {
      if (mounted.current) setActionError(errorMessage(error));
    } finally {
      if (mounted.current) setMarkingAll(false);
    }
    if (mounted.current) await reload();
  };

  /** Fire and forget: the link navigates at once; a failure only leaves the notification unread. */
  const handleOpenTrail = (notification: NotificationItem) => {
    if (!notification.is_read) void markRead(notification.id).catch(() => undefined);
  };

  // A new page or filter shows the spinner; background reloads (after an action or an event) keep the list on screen.
  const changePage = (value: number) => {
    setLoading(true);
    setPage(value);
  };
  const changeFilter = (value: boolean) => {
    setLoading(true);
    setUnreadOnly(value);
    setPage(1);
  };
  const retry = () => {
    setLoading(true);
    void load({ page, unreadOnly });
  };

  const hasUnread = (unread ?? loaded?.unreadCount ?? 0) > 0;
  return (
    <section aria-labelledby="notifications-heading">
      <h1 id="notifications-heading">Obaveštenja</h1>
      <div className="notifications-toolbar">
        <label>
          <input
            type="checkbox"
            checked={unreadOnly}
            onChange={(event) => changeFilter(event.target.checked)}
          />{' '}
          Samo nepročitana
        </label>
        <button
          type="button"
          disabled={markingAll || !hasUnread}
          onClick={() => void handleMarkAll()}
        >
          Označi sve kao pročitano
        </button>
      </div>
      <ErrorMessage message={actionError} />
      {loading && <Spinner />}
      {!loading && loadError && <ErrorMessage message={loadError} onRetry={retry} />}
      {!loading && !loadError && loaded && loaded.items.length === 0 && (
        <p>{unreadOnly ? 'Nema nepročitanih obaveštenja.' : 'Nemate obaveštenja.'}</p>
      )}
      {!loading && !loadError && loaded && loaded.items.length > 0 && (
        <>
          <ul className="notification-list">
            {loaded.items.map((item) => (
              <NotificationListItem
                key={item.id}
                notification={item}
                busy={busyIds.has(item.id)}
                onMarkRead={(id) => void handleMarkRead(id)}
                onOpenTrail={handleOpenTrail}
              />
            ))}
          </ul>
          <Pagination page={page} pages={loaded.meta.pages} onPageChange={changePage} />
        </>
      )}
    </section>
  );
}
