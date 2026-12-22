import type { RouteObject } from 'react-router';
import type { NavEntry } from '../../app/types';
import { ProtectedRoute } from '../auth/ProtectedRoute';
import { NotificationBell } from './NotificationBell';
import { NotificationsPage } from './NotificationsPage';

/** After "Staze" (10), before "Moj profil" (900) and the user menu (1000). */
const BELL_ORDER = 800;

export const routes: RouteObject[] = [
  {
    element: <ProtectedRoute />,
    children: [{ path: 'notifications', element: <NotificationsPage /> }],
  },
];

export const navigation: NavEntry[] = [
  { id: 'notification-bell', order: BELL_ORDER, element: <NotificationBell /> },
];
