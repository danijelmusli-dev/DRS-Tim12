import { screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { hiker, renderAt } from '../auth/testUtils';
import { navigation, routes } from './routes';

const pages = [{ path: '/login', element: <p>login page</p> }, ...routes];

describe('profile routes', () => {
  it('sends a visitor to the login page', () => {
    renderAt('/profile', pages);
    expect(screen.getByText('login page')).toBeInTheDocument();
  });

  it('shows the profile to a logged-in user', () => {
    renderAt('/profile', pages, { user: hiker });
    expect(screen.getByRole('heading', { name: 'Moj profil' })).toBeInTheDocument();
  });

  it('adds a header link only for logged-in users', () => {
    const entry = navigation[0];
    expect(entry?.id).toBe('profile-link');
    renderAt('/', [{ path: '/', element: entry?.element }], { user: hiker });
    expect(screen.getByRole('link', { name: 'Moj profil' })).toHaveAttribute('href', '/profile');
  });

  it('adds no header link for a visitor', () => {
    renderAt('/', [{ path: '/', element: navigation[0]?.element }]);
    expect(screen.queryByRole('link')).not.toBeInTheDocument();
  });
});
