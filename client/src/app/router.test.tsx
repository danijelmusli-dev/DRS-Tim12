import { render, screen } from '@testing-library/react';
import type { PropsWithChildren } from 'react';
import { createMemoryRouter } from 'react-router';
import { RouterProvider } from 'react-router/dom';
import { describe, expect, it, vi } from 'vitest';
import { appRoutes } from './router';

// Other modules are faked so that their owners can implement them without touching these tests.
vi.mock('../features/auth/AuthProvider', () => ({
  AuthProvider: ({ children }: PropsWithChildren) => children,
}));
vi.mock('../realtime/SocketProvider', () => ({
  SocketProvider: ({ children }: PropsWithChildren) => children,
}));
vi.mock('../features/activity', () => ({
  FollowButton: ({ trailId }: { trailId: number }) => <p>follow {trailId}</p>,
  TrailLogs: ({ trailId }: { trailId: number }) => <p>logs {trailId}</p>,
}));
vi.mock('../features/weather', () => ({
  WeatherWidget: ({ trailId }: { trailId: number }) => <p>weather {trailId}</p>,
}));

function visit(path: string) {
  render(<RouterProvider router={createMemoryRouter(appRoutes, { initialEntries: [path] })} />);
}

describe('app routes', () => {
  it('shows the trail list at the root, inside the layout', () => {
    visit('/');
    expect(screen.getByRole('heading', { name: 'Staze' })).toBeInTheDocument();
    expect(screen.getByRole('navigation', { name: 'Glavna navigacija' })).toHaveTextContent(
      'Staze',
    );
  });

  it('passes the trail id to the components of other modules', () => {
    visit('/trails/7');
    expect(screen.getByRole('heading', { name: 'Staza #7' })).toBeInTheDocument();
    expect(screen.getByText('follow 7')).toBeInTheDocument();
    expect(screen.getByText('weather 7')).toBeInTheDocument();
    expect(screen.getByText('logs 7')).toBeInTheDocument();
  });

  it.each(['/trails/abc', '/trails/0', '/nepostojece'])('shows "not found" for %s', (path) => {
    visit(path);
    expect(screen.getByRole('heading', { name: 'Stranica nije pronađena' })).toBeInTheDocument();
  });
});
