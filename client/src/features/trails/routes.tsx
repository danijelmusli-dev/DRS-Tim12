import { NavLink, type RouteObject } from 'react-router';
import type { NavEntry } from '../../app/types';
import { ProtectedRoute } from '../auth/ProtectedRoute';
import { RoleRoute } from '../auth/RoleRoute';
import { TrailDetailPage } from './TrailDetailPage';
import { EditTrailPage, NewTrailPage } from './TrailFormPages';
import { TrailListPage } from './TrailListPage';

// The trails API needs a login, so the pages do too (docs/contracts/api/trails.md).
export const routes: RouteObject[] = [
  {
    element: <ProtectedRoute />,
    children: [
      { index: true, element: <TrailListPage /> },
      { path: 'trails/:trailId', element: <TrailDetailPage /> },
    ],
  },
  {
    element: <RoleRoute roles={['author']} />,
    children: [
      { path: 'trails/new', element: <NewTrailPage /> },
      { path: 'trails/:trailId/edit', element: <EditTrailPage /> },
    ],
  },
];

export const navigation: NavEntry[] = [
  {
    id: 'trails',
    order: 10,
    element: (
      <NavLink to="/" end>
        Staze
      </NavLink>
    ),
  },
];
