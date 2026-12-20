import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { createMemoryRouter } from 'react-router';
import { RouterProvider } from 'react-router/dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { AuthProvider } from '../auth/AuthProvider';
import { fetchCurrentUser, loginRequest, logoutRequest } from '../auth/authApi';
import { LoginPage } from '../auth/LoginPage';
import { wasPasswordChanged } from '../auth/passwordNotice';
import { ProtectedRoute } from '../auth/ProtectedRoute';
import { hiker } from '../auth/testUtils';
import { setToken } from '../auth/tokenStorage';
import { ProfilePage } from './ProfilePage';
import { updateProfile } from './profileApi';

vi.mock('../auth/authApi', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../auth/authApi')>()),
  fetchCurrentUser: vi.fn(),
  loginRequest: vi.fn(),
  logoutRequest: vi.fn(),
}));

vi.mock('./profileApi', async (importOriginal) => ({
  ...(await importOriginal<typeof import('./profileApi')>()),
  updateProfile: vi.fn(),
}));

/** The real session and route guard: a fixed auth state would never redirect and hide navigation bugs. */
function openProfile() {
  const router = createMemoryRouter(
    [
      { path: '/login', element: <LoginPage /> },
      { element: <ProtectedRoute />, children: [{ path: '/profile', element: <ProfilePage /> }] },
    ],
    { initialEntries: ['/profile'] },
  );
  render(
    <AuthProvider>
      <RouterProvider router={router} />
    </AuthProvider>,
  );
  return router;
}

async function changePassword() {
  const user = userEvent.setup();
  await user.type(await screen.findByLabelText(/Nova lozinka/), 'novaLozinka9');
  await user.type(screen.getByLabelText(/Trenutna lozinka/), 'lozinka123');
  await user.click(screen.getByRole('button', { name: 'Sačuvaj izmene' }));
}

beforeEach(() => {
  sessionStorage.clear();
  setToken('stored-token');
  vi.mocked(fetchCurrentUser).mockReset().mockResolvedValue(hiker);
  vi.mocked(loginRequest).mockReset().mockResolvedValue({ access_token: 'new-token', user: hiker });
  vi.mocked(logoutRequest).mockReset().mockResolvedValue(undefined);
  vi.mocked(updateProfile).mockReset().mockResolvedValue(hiker);
});

describe('password change with the real session', () => {
  it('lands on the login page with the notice', async () => {
    const router = openProfile();
    await changePassword();
    await waitFor(() => expect(router.state.location.pathname).toBe('/login'));
    expect(await screen.findByText(/Lozinka je promenjena/)).toBeInTheDocument();
    expect(logoutRequest).toHaveBeenCalledOnce();
  });

  it('returns to the profile after the next login and forgets the notice', async () => {
    const router = openProfile();
    await changePassword();
    await screen.findByText(/Lozinka je promenjena/);
    const user = userEvent.setup();
    await user.type(screen.getByLabelText('Email'), 'marko@example.com');
    await user.type(screen.getByLabelText('Lozinka'), 'novaLozinka9');
    await user.click(screen.getByRole('button', { name: 'Prijavi se' }));
    await waitFor(() => expect(router.state.location.pathname).toBe('/profile'));
    expect(loginRequest).toHaveBeenCalledWith('marko@example.com', 'novaLozinka9');
    expect(wasPasswordChanged()).toBe(false);
  });
});
