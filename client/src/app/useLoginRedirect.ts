import { useEffect } from 'react';
import { useLocation, useNavigate } from 'react-router';
import { onUnauthorized } from './api';

/** The login page itself belongs to features/auth. */
export const LOGIN_PATH = '/login';
/** The request with which features/auth checks a stored token. */
const SESSION_CHECK_URL = '/auth/me';

/**
 * Sends the user to the login page when the server rejects the token, and remembers the page in
 * `location.state.from`. A failed session check only logs the visitor out: public pages stay open,
 * and protected routes redirect by themselves.
 */
export function useLoginRedirect(): void {
  const navigate = useNavigate();
  const location = useLocation();
  useEffect(
    () =>
      onUnauthorized((requestUrl) => {
        if (requestUrl === SESSION_CHECK_URL || location.pathname === LOGIN_PATH) return;
        void navigate(LOGIN_PATH, { replace: true, state: { from: location } });
      }),
    [navigate, location],
  );
}
