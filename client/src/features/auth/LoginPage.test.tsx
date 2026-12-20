import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '../../app/api/errors';
import { LoginPage } from './LoginPage';
import { markPasswordChanged, wasPasswordChanged } from './passwordNotice';
import { hiker, renderAt } from './testUtils';

const routes = [
  { path: '/login', element: <LoginPage /> },
  { path: '/', element: <p>home</p> },
  { path: '/secret', element: <p>secret</p> },
];

async function fill(email: string, password: string) {
  const user = userEvent.setup();
  if (email) await user.type(screen.getByLabelText('Email'), email);
  if (password) await user.type(screen.getByLabelText('Lozinka'), password);
  await user.click(screen.getByRole('button', { name: 'Prijavi se' }));
}

describe('LoginPage', () => {
  beforeEach(() => {
    sessionStorage.clear();
  });

  it('does not send a request with an invalid email', async () => {
    const login = vi.fn();
    renderAt('/login', routes, { login });
    await fill('not-an-email', 'lozinka123');
    expect(await screen.findByText('Unesite ispravnu email adresu.')).toBeInTheDocument();
    expect(login).not.toHaveBeenCalled();
  });

  it('does not send a request without a password', async () => {
    const login = vi.fn();
    renderAt('/login', routes, { login });
    await fill('marko@example.com', '');
    expect(await screen.findByText('Polje je obavezno.')).toBeInTheDocument();
    expect(login).not.toHaveBeenCalled();
  });

  it('logs in with the trimmed, lower-case email and goes home', async () => {
    const login = vi.fn().mockResolvedValue(undefined);
    const router = renderAt('/login', routes, { login });
    await fill('  Marko@Example.com ', 'lozinka123');
    await waitFor(() => expect(router.state.location.pathname).toBe('/'));
    expect(login).toHaveBeenCalledWith('marko@example.com', 'lozinka123');
  });

  it('shows how long the account stays locked (423)', async () => {
    const login = vi.fn().mockRejectedValue(
      new ApiError(423, 'ACCOUNT_LOCKED', 'Too many failed attempts.', undefined, {
        error: { retry_after_seconds: 842 },
      }),
    );
    renderAt('/login', routes, { login });
    await fill('marko@example.com', 'pogresna1');
    expect(await screen.findByRole('alert')).toHaveTextContent('14 min 2 s');
  });

  it('shows the server message for wrong credentials (401)', async () => {
    const login = vi
      .fn()
      .mockRejectedValue(new ApiError(401, 'UNAUTHORIZED', 'Invalid email or password.'));
    renderAt('/login', routes, { login });
    await fill('marko@example.com', 'pogresna1');
    expect(await screen.findByRole('alert')).toHaveTextContent('Invalid email or password.');
  });

  it('returns to the page the user came from', async () => {
    const login = vi.fn().mockResolvedValue(undefined);
    const router = renderAt('/login', routes, { login });
    await router.navigate('/login', { state: { from: { pathname: '/secret', search: '?a=1' } } });
    await fill('marko@example.com', 'lozinka123');
    await waitFor(() => expect(router.state.location.pathname).toBe('/secret'));
    expect(router.state.location.search).toBe('?a=1');
  });

  it.each(['//evil.example', 'https://evil.example', '/login', '/register'])(
    'ignores an unsafe or pointless return page (%s)',
    async (pathname) => {
      const login = vi.fn().mockResolvedValue(undefined);
      const router = renderAt('/login', routes, { login });
      await router.navigate('/login', { state: { from: { pathname } } });
      await fill('marko@example.com', 'lozinka123');
      await waitFor(() => expect(router.state.location.pathname).toBe('/'));
    },
  );

  it('tells the user that the password was changed', () => {
    markPasswordChanged();
    renderAt('/login', routes);
    expect(screen.getByRole('status')).toHaveTextContent('Lozinka je promenjena');
  });

  it('shows no password notice by default', () => {
    renderAt('/login', routes);
    expect(screen.queryByText(/Lozinka je promenjena/)).not.toBeInTheDocument();
  });

  it('forgets the password notice after a successful login', async () => {
    markPasswordChanged();
    const login = vi.fn().mockResolvedValue(undefined);
    const router = renderAt('/login', routes, { login });
    await fill('marko@example.com', 'novaLozinka9');
    await waitFor(() => expect(router.state.location.pathname).toBe('/'));
    expect(wasPasswordChanged()).toBe(false);
  });

  it('keeps the password notice after a failed login', async () => {
    markPasswordChanged();
    const login = vi.fn().mockRejectedValue(new ApiError(401, 'INVALID_CREDENTIALS', 'Wrong.'));
    renderAt('/login', routes, { login });
    await fill('marko@example.com', 'pogresna1');
    await screen.findByRole('alert');
    expect(wasPasswordChanged()).toBe(true);
  });

  it('shows no form while the stored token is being checked', () => {
    renderAt('/login', routes, { isLoading: true });
    expect(screen.queryByLabelText('Email')).not.toBeInTheDocument();
  });

  it('sends a user who is already logged in away', () => {
    renderAt('/login', routes, { user: hiker });
    expect(screen.getByText('home')).toBeInTheDocument();
  });
});
