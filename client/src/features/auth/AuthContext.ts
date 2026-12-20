import { createContext } from 'react';
import type { User } from './types';

export interface AuthContextValue {
  /** From `GET /api/auth/me`; null when logged out. */
  user: User | null;
  /** True while the stored token is being checked at start. */
  isLoading: boolean;
  login(email: string, password: string): Promise<void>;
  /** `POST /api/auth/logout`, then the token is removed (also when the request fails). */
  logout(): Promise<void>;
  /** Call after `role_request.reviewed`. */
  refreshUser(): Promise<void>;
}

const NOT_MOUNTED = 'AuthProvider is not mounted.';

/** Used outside the provider (isolated tests of other modules): logged out, actions reject. */
export const loggedOutValue: AuthContextValue = {
  user: null,
  isLoading: false,
  login: () => Promise.reject(new Error(NOT_MOUNTED)),
  logout: () => Promise.reject(new Error(NOT_MOUNTED)),
  refreshUser: () => Promise.reject(new Error(NOT_MOUNTED)),
};

export const AuthContext = createContext<AuthContextValue>(loggedOutValue);
