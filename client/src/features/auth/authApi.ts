import { apiClient } from '../../app/api';
import type { Envelope } from '../../app/api/types';
import { ApiError } from '../../app/api/errors';
import type { User } from './types';
import type { RegistrationData } from './validation';

const AUTH_PATH = '/auth';
export const ACCOUNT_LOCKED = 'ACCOUNT_LOCKED';
export const CONFLICT = 'CONFLICT';

interface LoginResponse {
  access_token: string;
  user: User;
}

/** No token is sent, and a 401 (wrong credentials) must not end a session. */
export async function loginRequest(email: string, password: string): Promise<LoginResponse> {
  const response = await apiClient.post<Envelope<LoginResponse>>(
    `${AUTH_PATH}/login`,
    { email, password },
    { skipAuth: true },
  );
  return response.data.data;
}

export async function registerRequest(data: RegistrationData): Promise<User> {
  const response = await apiClient.post<Envelope<{ user: User }>>(`${AUTH_PATH}/register`, data, {
    skipAuth: true,
  });
  return response.data.data.user;
}

export async function logoutRequest(): Promise<void> {
  await apiClient.post(`${AUTH_PATH}/logout`);
}

export async function fetchCurrentUser(): Promise<User> {
  const response = await apiClient.get<Envelope<{ user: User }>>(`${AUTH_PATH}/me`);
  return response.data.data.user;
}

/** Seconds until the account is unlocked (`error.retry_after_seconds`), or null when the error is not a lock. */
export function lockSeconds(error: unknown): number | null {
  if (!(error instanceof ApiError) || error.code !== ACCOUNT_LOCKED) return null;
  const seconds = (error.body as { error?: { retry_after_seconds?: unknown } } | undefined)?.error
    ?.retry_after_seconds;
  return typeof seconds === 'number' && seconds > 0 ? Math.ceil(seconds) : null;
}
