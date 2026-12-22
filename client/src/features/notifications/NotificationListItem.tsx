import { Link } from 'react-router';
import type { NotificationItem } from '../../realtime';

const TIME_FORMAT = new Intl.DateTimeFormat('sr-Latn', { dateStyle: 'medium', timeStyle: 'short' });

/** Local time; an unreadable value is shown as a dash instead of breaking the list. */
function formatTime(iso: string): string {
  const date = new Date(iso);
  return Number.isNaN(date.getTime()) ? '—' : TIME_FORMAT.format(date);
}

export interface NotificationListItemProps {
  notification: NotificationItem;
  busy: boolean;
  onMarkRead: (id: number) => void;
  /** Opening the trail from a notification also marks it read. */
  onOpenTrail: (notification: NotificationItem) => void;
}

export function NotificationListItem({
  notification,
  busy,
  onMarkRead,
  onOpenTrail,
}: NotificationListItemProps) {
  const { id, message, created_at, is_read, trail_id } = notification;
  return (
    <li className={is_read ? 'notification' : 'notification notification-unread'}>
      <div className="notification-body">
        {/* React renders the message as text; it is never HTML. */}
        <p className="notification-message">
          {!is_read && <span className="notification-new">Novo</span>}
          {message}
        </p>
        <time dateTime={created_at} className="notification-time">
          {formatTime(created_at)}
        </time>
        {typeof trail_id === 'number' && (
          <Link to={`/trails/${trail_id}`} onClick={() => onOpenTrail(notification)}>
            Otvori stazu
          </Link>
        )}
      </div>
      {!is_read && (
        <button type="button" disabled={busy} onClick={() => onMarkRead(id)}>
          Označi kao pročitano
        </button>
      )}
    </li>
  );
}
