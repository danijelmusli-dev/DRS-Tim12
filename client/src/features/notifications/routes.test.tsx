import { screen } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { navigation as profileNavigation } from '../profile/routes';
import { navigation as trailNavigation } from '../trails/routes';
import { hiker, renderAt } from '../auth/testUtils';
import { fetchNotifications, fetchUnreadCount } from './notificationsApi';
import { navigation, routes } from './routes';
import { resetUnreadStore } from './unreadStore';

vi.mock('../../realtime', async () => (await import('./socketMock')).realtimeMock);
vi.mock('./notificationsApi', () => ({
  PAGE_SIZE: 10,
  fetchNotifications: vi.fn(),
  fetchUnreadCount: vi.fn(),
}));

beforeEach(() => {
  resetUnreadStore();
  vi.mocked(fetchUnreadCount).mockResolvedValue(0);
  vi.mocked(fetchNotifications).mockResolvedValue({
    items: [],
    unreadCount: 0,
    meta: { page: 1, per_page: 10, total: 0, pages: 0 },
  });
});

describe('notifications routes', () => {
  it('sends a visitor to the login page', () => {
    renderAt('/notifications', [{ path: '/login', element: <p>login page</p> }, ...routes]);
    expect(screen.getByText('login page')).toBeInTheDocument();
    expect(fetchNotifications).not.toHaveBeenCalled();
  });

  it('shows the page to a logged-in user', async () => {
    renderAt('/notifications', routes, { user: hiker });
    expect(await screen.findByRole('heading', { name: 'Obaveštenja' })).toBeInTheDocument();
  });

  it('puts the bell between the trails link and the profile link', () => {
    const [bell] = navigation;
    expect(bell?.id).toBe('notification-bell');
    expect(bell?.order).toBeGreaterThan(trailNavigation[0]?.order ?? Infinity);
    expect(bell?.order).toBeLessThan(profileNavigation[0]?.order ?? 0);
  });
});
