import { act, render } from '@testing-library/react';
import { createMemoryRouter, type RouteObject } from 'react-router';
import { RouterProvider } from 'react-router/dom';
import { vi } from 'vitest';
import type { NotificationItem } from '../../realtime';
import { AuthContext, loggedOutValue } from '../auth/AuthContext';
import { hiker } from '../auth/testUtils';
import type { User } from '../auth/types';

export const otherHiker: User = { ...hiker, id: 6, email: 'ana@example.com', first_name: 'Ana' };

export function makeItem(id: number, overrides: Partial<NotificationItem> = {}): NotificationItem {
  return {
    id,
    type: 'storm_alert',
    trail_id: 42,
    log_id: null,
    message: `Poruka ${id}`,
    payload: {},
    is_read: false,
    read_at: null,
    created_at: '2026-12-10T12:30:00Z',
    ...overrides,
  };
}

export function deferred<T>() {
  let resolve!: (value: T) => void;
  let reject!: (error: unknown) => void;
  const promise = new Promise<T>((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return { promise, resolve, reject };
}

const refreshUser = vi.fn(() => Promise.resolve());

/** Renders `routes` at `path` for `user`; `rerenderAs` switches the logged-in user without a new router. */
export function mount(
  routes: RouteObject[],
  path: string,
  user: User | null,
  wrapper?: (node: React.ReactNode) => React.ReactNode,
) {
  const router = createMemoryRouter(routes, { initialEntries: [path] });
  const tree = (current: User | null) => {
    const inner = (
      <AuthContext value={{ ...loggedOutValue, user: current, refreshUser }}>
        <RouterProvider router={router} />
      </AuthContext>
    );
    return wrapper ? wrapper(inner) : inner;
  };
  const view = render(<>{tree(user)}</>);
  return {
    router,
    ...view,
    rerenderAs: (next: User | null) => act(() => view.rerender(<>{tree(next)}</>)),
  };
}
