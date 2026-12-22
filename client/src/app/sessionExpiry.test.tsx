import { render, screen, waitFor } from '@testing-library/react';
import { AxiosError, AxiosHeaders, type InternalAxiosRequestConfig } from 'axios';
import type { PropsWithChildren } from 'react';
import { createMemoryRouter } from 'react-router';
import { RouterProvider } from 'react-router/dom';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { getToken, setToken } from '../features/auth/tokenStorage';
import { apiClient } from './api';
import { appRoutes } from './router';

// Unlike router.test.tsx, the real AuthProvider runs here: it checks the stored token at start.
vi.mock('../realtime/SocketProvider', () => ({
  SocketProvider: ({ children }: PropsWithChildren) => children,
}));
vi.mock('./HealthStatus', () => ({ HealthStatus: () => null }));

const originalAdapter = apiClient.defaults.adapter;

beforeEach(() => {
  apiClient.defaults.adapter = (config: InternalAxiosRequestConfig) => {
    const response = { status: 401, statusText: '', data: {}, headers: new AxiosHeaders(), config };
    return Promise.reject(new AxiosError('failed', undefined, config, null, response));
  };
});

afterEach(() => {
  apiClient.defaults.adapter = originalAdapter;
});

it('leaves a visitor with an expired token on a public page, logged out', async () => {
  setToken('expired');
  const router = createMemoryRouter(appRoutes, { initialEntries: ['/register'] });
  render(<RouterProvider router={router} />);

  expect(await screen.findByRole('link', { name: 'Prijava' })).toBeInTheDocument();
  await waitFor(() => expect(getToken()).toBeNull());
  expect(router.state.location.pathname).toBe('/register');
});
