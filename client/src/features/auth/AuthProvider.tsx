import { useCallback, useEffect, useMemo, useRef, useState, type PropsWithChildren } from 'react';
import { onUnauthorized } from '../../app/api';
import { AuthContext, type AuthContextValue } from './AuthContext';
import { fetchCurrentUser, loginRequest, logoutRequest } from './authApi';
import { clearToken, getToken, setToken } from './tokenStorage';
import type { User } from './types';

export function AuthProvider({ children }: PropsWithChildren) {
  const [user, setUser] = useState<User | null>(null);
  // A stored token has to be checked before the app knows who is logged in.
  const [isLoading, setIsLoading] = useState(() => getToken() !== null);
  // Bumped on every login, logout and 401. A /me answer that started before the bump is stale and is dropped.
  const session = useRef(0);
  const startNewSession = useCallback(() => {
    session.current += 1;
    setIsLoading(false); // whatever the start-up check says no longer matters
  }, []);

  useEffect(() => {
    if (getToken() === null) return;
    let cancelled = false;
    const startedIn = session.current;
    const isCurrent = () => !cancelled && session.current === startedIn;
    fetchCurrentUser()
      .then((current) => {
        if (isCurrent()) setUser(current);
      })
      .catch(() => {
        // A rejected token was already removed by the API client. An unreachable server leaves the token in
        // storage, but this visit is logged out: the next page load checks it again.
        if (isCurrent()) setUser(null);
      })
      .finally(() => {
        if (!cancelled) setIsLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  // The server rejected our token (expired, logged out elsewhere, account deleted).
  useEffect(
    () =>
      onUnauthorized(() => {
        startNewSession();
        setUser(null);
      }),
    [startNewSession],
  );

  const login = useCallback(
    async (email: string, password: string) => {
      const result = await loginRequest(email, password);
      startNewSession();
      setToken(result.access_token);
      setUser(result.user);
    },
    [startNewSession],
  );

  const logout = useCallback(async () => {
    try {
      await logoutRequest();
    } catch {
      // The session ends locally even when the server cannot be reached.
    } finally {
      startNewSession();
      clearToken();
      setUser(null);
    }
  }, [startNewSession]);

  const refreshUser = useCallback(async () => {
    const startedIn = session.current;
    const current = await fetchCurrentUser();
    if (session.current === startedIn) setUser(current);
  }, []);

  const value = useMemo<AuthContextValue>(
    () => ({ user, isLoading, login, logout, refreshUser }),
    [user, isLoading, login, logout, refreshUser],
  );
  return <AuthContext value={value}>{children}</AuthContext>;
}
