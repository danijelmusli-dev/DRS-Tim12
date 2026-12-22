import { Link } from 'react-router';
import { useAuth } from '../auth/useAuth';
import { useUnreadCount } from './unreadStore';
import { useUnreadSync } from './useUnreadSync';
import { badgeText, bellLabel } from './unreadLabel';
import './notifications.css';

export const NOTIFICATIONS_PATH = '/notifications';

/** Header bell with the unread badge (REQ-48). Only for logged-in users; the toast comes from the SocketProvider. */
export function NotificationBell() {
  const { user } = useAuth();
  useUnreadSync(); // also empties the store on logout, so it runs for visitors too
  const count = useUnreadCount();
  if (!user) return null;
  const badge = badgeText(count);
  return (
    <Link to={NOTIFICATIONS_PATH} className="bell" aria-label={bellLabel(count)}>
      <svg
        className="bell-icon"
        viewBox="0 0 24 24"
        width="22"
        height="22"
        aria-hidden="true"
        focusable="false"
      >
        <path
          fill="currentColor"
          d="M12 22a2.5 2.5 0 0 0 2.45-2h-4.9A2.5 2.5 0 0 0 12 22Zm7-6V11a7 7 0 0 0-5-6.7V3a2 2 0 0 0-4 0v1.3A7 7 0 0 0 5 11v5l-2 2v1h18v-1l-2-2Z"
        />
      </svg>
      {badge && (
        <span className="bell-badge" aria-hidden="true">
          {badge}
        </span>
      )}
    </Link>
  );
}
