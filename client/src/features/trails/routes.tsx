import { NavLink, type RouteObject } from 'react-router';
import type { NavEntry } from '../../app/types';
import { TrailDetailPage } from './TrailDetailPage';
import { TrailListPage } from './TrailListPage';

export const routes: RouteObject[] = [
  { index: true, element: <TrailListPage /> },
  { path: 'trails/:trailId', element: <TrailDetailPage /> },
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
