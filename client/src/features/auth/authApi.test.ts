import type { InternalAxiosRequestConfig } from 'axios';
import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import { apiClient } from '../../app/api';
import { ApiError } from '../../app/api/errors';
import {
  ACCOUNT_LOCKED,
  fetchCurrentUser,
  lockSeconds,
  loginRequest,
  logoutRequest,
  registerRequest,
} from './authApi';
import { clearToken, setToken } from './tokenStorage';
import { hiker } from './testUtils';
import type { RegistrationData } from './validation';

const originalAdapter = apiClient.defaults.adapter;
let sent: InternalAxiosRequestConfig[];

function reply(data: unknown, status = 200) {
  apiClient.defaults.adapter = (config) => {
    sent.push(config);
    return Promise.resolve({ status, statusText: '', data, headers: {}, config });
  };
}

beforeEach(() => {
  sent = [];
  setToken('current-token');
});
afterEach(() => {
  apiClient.defaults.adapter = originalAdapter;
  clearToken();
});

describe('auth endpoints', () => {
  it('logs in on POST /auth/login without sending the stored token', async () => {
    reply({ data: { access_token: 'abc', token_type: 'Bearer', expires_in: 1800, user: hiker } });
    const result = await loginRequest('marko@example.com', 'lozinka123');
    expect(result.access_token).toBe('abc');
    expect(sent[0]?.method).toBe('post');
    expect(sent[0]?.url).toBe('/auth/login');
    expect(JSON.parse(sent[0]?.data as string)).toEqual({
      email: 'marko@example.com',
      password: 'lozinka123',
    });
    expect(sent[0]?.headers.Authorization).toBeUndefined();
  });

  it('registers on POST /auth/register without a token and returns the user', async () => {
    reply({ data: { user: hiker } }, 201);
    const user = await registerRequest({ email: 'marko@example.com' } as RegistrationData);
    expect(user).toEqual(hiker);
    expect(sent[0]?.url).toBe('/auth/register');
    expect(sent[0]?.headers.Authorization).toBeUndefined();
  });

  it('logs out on POST /auth/logout with the token', async () => {
    reply(null, 204);
    await logoutRequest();
    expect(sent[0]?.method).toBe('post');
    expect(sent[0]?.url).toBe('/auth/logout');
    expect(sent[0]?.headers.Authorization).toBe('Bearer current-token');
  });

  it('loads the current user from GET /auth/me with the token', async () => {
    reply({ data: { user: hiker } });
    expect(await fetchCurrentUser()).toEqual(hiker);
    expect(sent[0]?.method).toBe('get');
    expect(sent[0]?.url).toBe('/auth/me');
    expect(sent[0]?.headers.Authorization).toBe('Bearer current-token');
  });
});

describe('lockSeconds', () => {
  const locked = (retry: unknown, code = ACCOUNT_LOCKED) =>
    new ApiError(423, code, 'Locked.', undefined, { error: { retry_after_seconds: retry } });

  it('returns the remaining seconds, rounded up', () => {
    expect(lockSeconds(locked(842))).toBe(842);
    expect(lockSeconds(locked(841.2))).toBe(842);
  });

  it.each([0, -5, '30', null, undefined])('returns null for an unusable value (%s)', (value) => {
    expect(lockSeconds(locked(value))).toBeNull();
  });

  it('returns null for other errors', () => {
    expect(lockSeconds(locked(60, 'UNAUTHORIZED'))).toBeNull();
    expect(lockSeconds(new Error('boom'))).toBeNull();
  });
});
