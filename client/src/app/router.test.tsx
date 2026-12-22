import { render, screen, waitFor } from '@testing-library/react';
import { AxiosError, AxiosHeaders, type InternalAxiosRequestConfig } from 'axios';
import type { PropsWithChildren } from 'react';
import { createMemoryRouter } from 'react-router';
import { RouterProvider } from 'react-router/dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { getToken, setToken } from '../features/auth/tokenStorage';
import { apiClient } from './api';
import { appRoutes } from './router';
import type { FeatureModule } from './types';

// Other modules are faked so that their owners can implement them without touching these tests.
const session = vi.hoisted(() => ({ loggedIn: true }));
vi.mock('../features/auth/AuthProvider', async () => {
  const { AuthContext, loggedOutValue } = await import('../features/auth/AuthContext');
  const { hiker } = await import('../features/auth/testUtils');
  return {
    AuthProvider: ({ children }: PropsWithChildren) => (
      <AuthContext value={{ ...loggedOutValue, user: session.loggedIn ? hiker : null }}>
        {children}
      </AuthContext>
    ),
  };
});
vi.mock('../features/trails/trailsApi', async (importOriginal) => {
  const { massifs, trail, summary, pageOf } = await import('../features/trails/testData');
  return {
    ...(await importOriginal<typeof import('../features/trails/trailsApi')>()),
    listMassifs: vi.fn().mockResolvedValue(massifs),
    listTrails: vi.fn().mockResolvedValue(pageOf([summary])),
    getTrail: vi.fn().mockResolvedValue(trail),
  };
});
vi.mock('../realtime/SocketProvider', () => ({
  SocketProvider: ({ children }: PropsWithChildren) => children,
}));
vi.mock('./HealthStatus', () => ({ HealthStatus: () => <p>health</p> }));
vi.mock('../features/activity', () => ({
  FollowButton: ({ trailId }: { trailId: number }) => <p>follow {trailId}</p>,
  TrailLogs: ({ trailId }: { trailId: number }) => <p>logs {trailId}</p>,
}));
vi.mock('../features/weather', () => ({
  WeatherWidget: ({ trailId }: { trailId: number }) => <p>weather {trailId}</p>,
}));

function reject401(config: InternalAxiosRequestConfig) {
  const response = { status: 401, statusText: '', data: {}, headers: new AxiosHeaders(), config };
  return Promise.reject(new AxiosError('failed', undefined, config, null, response));
}

function visit(path: string | { pathname: string; state: unknown }) {
  const router = createMemoryRouter(appRoutes, { initialEntries: [path] });
  render(<RouterProvider router={router} />);
  return router;
}

describe('app routes', () => {
  beforeEach(() => {
    session.loggedIn = true;
  });

  it('shows the trail list at the root, inside the layout', async () => {
    visit('/');
    expect(await screen.findByText('Uspon na Midžor')).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Staze' })).toBeInTheDocument();
    expect(screen.getByRole('navigation', { name: 'Glavna navigacija' })).toHaveTextContent(
      'Staze',
    );
    expect(screen.getByRole('contentinfo')).toHaveTextContent('health');
  });

  it('passes the trail id to the components of other modules', async () => {
    visit('/trails/7');
    expect(await screen.findByRole('heading', { name: 'Uspon na Midžor' })).toBeInTheDocument();
    expect(screen.getByText('follow 7')).toBeInTheDocument();
    expect(screen.getByText('weather 7')).toBeInTheDocument();
    expect(screen.getByText('logs 7')).toBeInTheDocument();
  });

  it('includes the routes of every feature folder', () => {
    const modules = import.meta.glob<FeatureModule>('../features/*/routes.tsx', { eager: true });
    const registered = appRoutes[0]?.children?.[0]?.children ?? [];
    const exported = Object.values(modules).flatMap((feature) => feature.routes ?? []);
    expect(exported.length).toBeGreaterThan(0);
    for (const route of exported) expect(registered).toContain(route);
  });

  it('sends the user to the login page when the server rejects the token', async () => {
    setToken('expired');
    const router = visit('/trails/7');
    await expect(apiClient.get('/x', { adapter: reject401 })).rejects.toThrow();
    expect(getToken()).toBeNull();
    await waitFor(() => expect(router.state.location.pathname).toBe('/login'));
    expect(router.state.location.state).toMatchObject({ from: { pathname: '/trails/7' } });
  });

  it('keeps the remembered page when a token is rejected on the login page', async () => {
    setToken('expired');
    session.loggedIn = false;
    const from = { pathname: '/trails/7' };
    const router = visit({ pathname: '/login', state: { from } });
    await expect(apiClient.get('/x', { adapter: reject401 })).rejects.toThrow();
    expect(router.state.location.state).toEqual({ from });
  });

  it.each(['/trails/abc', '/trails/0', '/nepostojece'])('shows "not found" for %s', (path) => {
    visit(path);
    expect(screen.getByRole('heading', { name: 'Stranica nije pronađena' })).toBeInTheDocument();
  });
});
