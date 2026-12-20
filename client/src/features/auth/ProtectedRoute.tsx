import { Navigate, Outlet, useLocation } from 'react-router';
import { LOGIN_PATH } from '../../app/useLoginRedirect';
import { Spinner } from '../../shared/components';
import { useAuth } from './useAuth';

/** Logged-in users only; others go to the login page and come back afterwards. */
export function ProtectedRoute() {
  const { user, isLoading } = useAuth();
  const location = useLocation();
  if (isLoading) return <Spinner />;
  if (!user) return <Navigate to={LOGIN_PATH} replace state={{ from: location }} />;
  return <Outlet />;
}
