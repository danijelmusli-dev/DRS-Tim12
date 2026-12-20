import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import { hiker, renderAt } from './testUtils';
import { UserMenu } from './UserMenu';

const routes = [
  { path: '/', element: <UserMenu /> },
  { path: '/login', element: <p>login page</p> },
];

describe('UserMenu', () => {
  it('offers login and registration to a visitor', () => {
    renderAt('/', routes);
    expect(screen.getByRole('link', { name: 'Prijava' })).toHaveAttribute('href', '/login');
    expect(screen.getByRole('link', { name: 'Registracija' })).toHaveAttribute('href', '/register');
  });

  it('shows nothing while the stored token is checked', () => {
    renderAt('/', routes, { isLoading: true });
    expect(screen.queryByRole('link')).not.toBeInTheDocument();
    expect(screen.queryByRole('button')).not.toBeInTheDocument();
  });

  it('logs out and goes to the login page', async () => {
    const logout = vi.fn().mockResolvedValue(undefined);
    const router = renderAt('/', routes, { user: hiker, logout });
    expect(screen.getByText('Marko Marković')).toBeInTheDocument();
    await userEvent.setup().click(screen.getByRole('button', { name: 'Odjava' }));
    await waitFor(() => expect(router.state.location.pathname).toBe('/login'));
    expect(logout).toHaveBeenCalledOnce();
  });
});
