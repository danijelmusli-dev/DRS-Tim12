import { Navigate, Outlet, useLocation } from 'react-router';
import { LOGIN_PATH } from '../../app/useLoginRedirect';
import { Spinner } from '../../shared/components';
import type { Role } from './types';
import { useAuth } from './useAuth';

/** Logged-in users with one of `roles`. The server checks the role again on every request. */
export function RoleRoute({ roles }: { roles: Role[] }) {
  const { user, isLoading } = useAuth();
  const location = useLocation();
  if (isLoading) return <Spinner />;
  if (!user) return <Navigate to={LOGIN_PATH} replace state={{ from: location }} />;
  if (!roles.includes(user.role)) {
    return (
      <p role="alert" className="error-message">
        Nemate pravo pristupa ovoj stranici.
      </p>
    );
  }
  return <Outlet />;
}
