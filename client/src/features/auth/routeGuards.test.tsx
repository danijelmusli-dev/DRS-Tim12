import { screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { ProtectedRoute } from './ProtectedRoute';
import { RoleRoute } from './RoleRoute';
import { hiker, renderAt } from './testUtils';

const routes = [
  { path: '/login', element: <p>login page</p> },
  { element: <ProtectedRoute />, children: [{ path: '/secret', element: <p>secret</p> }] },
  {
    element: <RoleRoute roles={['admin']} />,
    children: [{ path: '/admin', element: <p>admin area</p> }],
  },
];

describe('ProtectedRoute', () => {
  it('sends a logged-out visitor to the login page', () => {
    renderAt('/secret', routes);
    expect(screen.getByText('login page')).toBeInTheDocument();
    expect(screen.queryByText('secret')).not.toBeInTheDocument();
  });

  it('waits while the stored token is checked, without redirecting', () => {
    renderAt('/secret', routes, { isLoading: true });
    expect(screen.getByRole('status')).toBeInTheDocument();
    expect(screen.queryByText('login page')).not.toBeInTheDocument();
  });

  it('shows the page to a logged-in user', () => {
    renderAt('/secret', routes, { user: hiker });
    expect(screen.getByText('secret')).toBeInTheDocument();
  });
});

describe('RoleRoute', () => {
  it('sends a logged-out visitor to the login page', () => {
    renderAt('/admin', routes);
    expect(screen.getByText('login page')).toBeInTheDocument();
  });

  it('refuses a role that is not allowed', () => {
    renderAt('/admin', routes, { user: hiker });
    expect(screen.getByRole('alert')).toHaveTextContent('Nemate pravo pristupa');
    expect(screen.queryByText('admin area')).not.toBeInTheDocument();
  });

  it('lets an allowed role in', () => {
    renderAt('/admin', routes, { user: { ...hiker, role: 'admin' } });
    expect(screen.getByText('admin area')).toBeInTheDocument();
  });
});
