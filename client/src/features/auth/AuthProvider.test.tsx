import { act, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { AxiosError, AxiosHeaders } from 'axios';
import { apiClient } from '../../app/api';
import { ApiError } from '../../app/api/errors';
import { AuthProvider } from './AuthProvider';
import { fetchCurrentUser, loginRequest, logoutRequest } from './authApi';
import { getToken, setToken } from './tokenStorage';
import { hiker } from './testUtils';
import { useAuth } from './useAuth';

vi.mock('./authApi', async (importOriginal) => ({
  ...(await importOriginal<typeof import('./authApi')>()),
  fetchCurrentUser: vi.fn(),
  loginRequest: vi.fn(),
  logoutRequest: vi.fn(),
}));

function Probe() {
  const { user, isLoading, login, logout, refreshUser } = useAuth();
  return (
    <>
      <p>{isLoading ? 'loading' : (user?.email ?? 'logged out')}</p>
      <button onClick={() => void login('marko@example.com', 'lozinka123').catch(() => undefined)}>
        login
      </button>
      <button onClick={() => void logout()}>logout</button>
      <button onClick={() => void refreshUser()}>refresh</button>
    </>
  );
}

function mount() {
  render(
    <AuthProvider>
      <Probe />
    </AuthProvider>,
  );
}

describe('AuthProvider', () => {
  beforeEach(() => {
    vi.mocked(fetchCurrentUser).mockReset();
    vi.mocked(loginRequest).mockReset();
    vi.mocked(logoutRequest).mockReset();
  });

  it('is logged out and does not call the server without a stored token', () => {
    mount();
    expect(screen.getByText('logged out')).toBeInTheDocument();
    expect(fetchCurrentUser).not.toHaveBeenCalled();
  });

  it('checks a stored token at start and loads the user', async () => {
    setToken('stored');
    vi.mocked(fetchCurrentUser).mockResolvedValue(hiker);
    mount();
    expect(screen.getByText('loading')).toBeInTheDocument();
    expect(await screen.findByText('marko@example.com')).toBeInTheDocument();
  });

  it('ends up logged out when the stored token is rejected', async () => {
    setToken('stale');
    vi.mocked(fetchCurrentUser).mockRejectedValue(new ApiError(401, 'UNAUTHORIZED', 'No.'));
    mount();
    expect(await screen.findByText('logged out')).toBeInTheDocument();
  });

  it('stores the token and the user on login', async () => {
    vi.mocked(loginRequest).mockResolvedValue({ access_token: 'new-token', user: hiker });
    mount();
    await userEvent.setup().click(screen.getByText('login'));
    expect(await screen.findByText('marko@example.com')).toBeInTheDocument();
    expect(getToken()).toBe('new-token');
  });

  it('logout calls the endpoint, removes the token and forgets the user', async () => {
    setToken('stored');
    vi.mocked(fetchCurrentUser).mockResolvedValue(hiker);
    vi.mocked(logoutRequest).mockResolvedValue(undefined);
    mount();
    await screen.findByText('marko@example.com');
    await userEvent.setup().click(screen.getByText('logout'));
    await waitFor(() => expect(screen.getByText('logged out')).toBeInTheDocument());
    expect(logoutRequest).toHaveBeenCalledOnce();
    expect(getToken()).toBeNull();
  });

  it('logout still ends the local session when the server cannot be reached', async () => {
    setToken('stored');
    vi.mocked(fetchCurrentUser).mockResolvedValue(hiker);
    vi.mocked(logoutRequest).mockRejectedValue(new ApiError(null, 'NETWORK_ERROR', 'Offline.'));
    mount();
    await screen.findByText('marko@example.com');
    await act(async () => {
      await userEvent.setup().click(screen.getByText('logout'));
    });
    expect(screen.getByText('logged out')).toBeInTheDocument();
    expect(getToken()).toBeNull();
  });

  it('stores nothing when the login is rejected', async () => {
    vi.mocked(loginRequest).mockRejectedValue(new ApiError(401, 'UNAUTHORIZED', 'No.'));
    mount();
    await userEvent.setup().click(screen.getByText('login'));
    await waitFor(() => expect(loginRequest).toHaveBeenCalled());
    expect(screen.getByText('logged out')).toBeInTheDocument();
    expect(getToken()).toBeNull();
  });

  it('forgets the user when the server answers 401 to a later request', async () => {
    setToken('stored');
    vi.mocked(fetchCurrentUser).mockResolvedValue(hiker);
    mount();
    await screen.findByText('marko@example.com');
    const original = apiClient.defaults.adapter;
    apiClient.defaults.adapter = (config) =>
      Promise.reject(
        new AxiosError('failed', undefined, config, null, {
          status: 401,
          statusText: '',
          data: { error: { code: 'UNAUTHORIZED', message: 'Expired.' } },
          headers: new AxiosHeaders(),
          config,
        }),
      );
    try {
      await act(async () => {
        await apiClient.get('/trails').catch(() => undefined);
      });
    } finally {
      apiClient.defaults.adapter = original;
    }
    expect(screen.getByText('logged out')).toBeInTheDocument();
  });

  it('refreshUser replaces the user with the current one', async () => {
    setToken('stored');
    vi.mocked(fetchCurrentUser).mockResolvedValueOnce(hiker);
    mount();
    await screen.findByText('marko@example.com');
    vi.mocked(fetchCurrentUser).mockResolvedValueOnce({ ...hiker, email: 'new@example.com' });
    await userEvent.setup().click(screen.getByText('refresh'));
    expect(await screen.findByText('new@example.com')).toBeInTheDocument();
  });

  it('drops a refresh that finishes after logout', async () => {
    setToken('stored');
    vi.mocked(fetchCurrentUser).mockResolvedValueOnce(hiker);
    vi.mocked(logoutRequest).mockResolvedValue(undefined);
    mount();
    await screen.findByText('marko@example.com');
    let finish: (user: typeof hiker) => void = () => undefined;
    vi.mocked(fetchCurrentUser).mockReturnValueOnce(new Promise((resolve) => (finish = resolve)));
    const user = userEvent.setup();
    await user.click(screen.getByText('refresh'));
    await user.click(screen.getByText('logout'));
    await screen.findByText('logged out');
    await act(async () => finish(hiker));
    expect(screen.getByText('logged out')).toBeInTheDocument();
  });

  it('keeps a new login when the start-up check of the old token finishes later', async () => {
    setToken('old');
    let finish: (user: typeof hiker) => void = () => undefined;
    vi.mocked(fetchCurrentUser).mockReturnValueOnce(new Promise((resolve) => (finish = resolve)));
    vi.mocked(loginRequest).mockResolvedValue({
      access_token: 'new-token',
      user: { ...hiker, email: 'second@example.com' },
    });
    mount();
    await userEvent.setup().click(screen.getByText('login'));
    await screen.findByText('second@example.com');
    await act(async () => finish(hiker));
    expect(screen.getByText('second@example.com')).toBeInTheDocument();
    expect(getToken()).toBe('new-token');
  });
});
