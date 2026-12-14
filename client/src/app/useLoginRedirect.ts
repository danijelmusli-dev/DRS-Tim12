import { useEffect } from 'react';
import { useNavigate } from 'react-router';
import { onUnauthorized } from './api';

/** The login page itself belongs to features/auth. */
export const LOGIN_PATH = '/login';

export function useLoginRedirect(): void {
  const navigate = useNavigate();
  useEffect(
    () =>
      onUnauthorized(() => {
        void navigate(LOGIN_PATH, { replace: true });
      }),
    [navigate],
  );
}
