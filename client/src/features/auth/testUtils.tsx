import { render } from '@testing-library/react';
import type { ReactNode } from 'react';
import { createMemoryRouter, type InitialEntry, type RouteObject } from 'react-router';
import { RouterProvider } from 'react-router/dom';
import { AuthContext, type AuthContextValue, loggedOutValue } from './AuthContext';
import type { User } from './types';

export const hiker: User = {
  id: 5,
  first_name: 'Marko',
  last_name: 'Marković',
  email: 'marko@example.com',
  birth_date: '1994-05-17',
  gender: 'male',
  country: 'Srbija',
  street: 'Knez Mihailova',
  street_number: '12a',
  role: 'hiker',
  avatar_url: null,
  created_at: '2026-12-10T09:00:00Z',
};

/** Renders `routes` with a fixed auth state, starting at `path` (or at a location with `state`). */
export function renderAt(
  path: InitialEntry,
  routes: RouteObject[],
  auth: Partial<AuthContextValue> = {},
  wrap: (children: ReactNode) => ReactNode = (children) => children,
) {
  const router = createMemoryRouter(routes, { initialEntries: [path] });
  render(
    <AuthContext value={{ ...loggedOutValue, ...auth }}>
      {wrap(<RouterProvider router={router} />)}
    </AuthContext>,
  );
  return router;
}
