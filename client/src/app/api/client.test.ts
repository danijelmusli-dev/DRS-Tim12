import { AxiosError, AxiosHeaders, CanceledError, type InternalAxiosRequestConfig } from 'axios';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { clearToken, getToken, setToken } from '../../features/auth/tokenStorage';
import { createApiClient, onUnauthorized } from './client';
import { ApiError } from './errors';

function fail(status: number, data: unknown) {
  return (config: InternalAxiosRequestConfig) => {
    const response = { status, statusText: '', data, headers: new AxiosHeaders(), config };
    return Promise.reject(new AxiosError('failed', undefined, config, null, response));
  };
}

function ok(config: InternalAxiosRequestConfig) {
  return Promise.resolve({
    status: 200,
    statusText: 'OK',
    data: { data: config.headers.Authorization ?? null },
    headers: {},
    config,
  });
}

const client = createApiClient('http://api.test/api');
const unsubscribers: Array<() => void> = [];
afterEach(() => {
  clearToken();
  unsubscribers.splice(0).forEach((unsubscribe) => unsubscribe());
});

function listen() {
  const listener = vi.fn();
  unsubscribers.push(onUnauthorized(listener));
  return listener;
}

const unauthorized = { error: { code: 'UNAUTHORIZED', message: 'Nope' } };

describe('request interceptor', () => {
  it('sends the stored token', async () => {
    setToken('abc');
    const response = await client.get('/x', { adapter: ok });
    expect(response.data.data).toBe('Bearer abc');
  });

  it('sends no Authorization header without a token', async () => {
    const response = await client.get('/x', { adapter: ok });
    expect(response.data.data).toBeNull();
  });
});

describe('error handling', () => {
  it('turns the error envelope into an ApiError', async () => {
    const body = {
      error: { code: 'VALIDATION_ERROR', message: 'Invalid', details: { name: ['Required'] } },
    };
    const error = await client.get('/x', { adapter: fail(422, body) }).catch((e: unknown) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({
      status: 422,
      code: 'VALIDATION_ERROR',
      message: 'Invalid',
      details: { name: ['Required'] },
    });
  });

  it('reads the envelope of a failed file download', async () => {
    const blob = new Blob([JSON.stringify({ error: { code: 'NOT_FOUND', message: 'Gone' } })]);
    const request = client.get('/x', { adapter: fail(404, blob) });
    await expect(request).rejects.toMatchObject({ code: 'NOT_FOUND', message: 'Gone' });
  });

  it('hides unexpected response bodies', async () => {
    const request = client.get('/x', { adapter: fail(500, '<html>stack trace</html>') });
    const error = await request.catch((e: unknown) => e);
    expect(error).toMatchObject({ status: 500, code: 'UNKNOWN' });
    expect((error as ApiError).message).not.toContain('stack');
  });

  it('reports an unreachable server', async () => {
    const adapter = (config: InternalAxiosRequestConfig) =>
      Promise.reject(new AxiosError('Network Error', 'ERR_NETWORK', config));
    const request = client.get('/x', { adapter });
    await expect(request).rejects.toMatchObject({ status: null, code: 'NETWORK_ERROR' });
  });

  it('leaves cancellations untouched', async () => {
    const adapter = () => Promise.reject(new CanceledError());
    await expect(client.get('/x', { adapter })).rejects.toBeInstanceOf(CanceledError);
  });
});

describe('rejected token', () => {
  it('clears the token and notifies listeners', async () => {
    setToken('abc');
    const listener = listen();
    await expect(client.get('/x', { adapter: fail(401, unauthorized) })).rejects.toThrow('Nope');
    expect(getToken()).toBeNull();
    expect(listener).toHaveBeenCalledExactlyOnceWith('/x');
  });

  it('ignores a 401 for a request sent without a token', async () => {
    const listener = listen();
    await expect(client.get('/x', { adapter: fail(401, unauthorized) })).rejects.toThrow();
    expect(listener).not.toHaveBeenCalled();
  });

  it('keeps a newer token when an old request fails late', async () => {
    setToken('old');
    const listener = listen();
    const adapter = (config: InternalAxiosRequestConfig) => {
      setToken('new');
      return fail(401, unauthorized)(config);
    };
    await expect(client.get('/x', { adapter })).rejects.toThrow();
    expect(getToken()).toBe('new');
    expect(listener).not.toHaveBeenCalled();
  });

  it('keeps the token on 403', async () => {
    setToken('abc');
    const body = { error: { code: 'FORBIDDEN', message: 'No' } };
    await expect(client.get('/x', { adapter: fail(403, body) })).rejects.toThrow();
    expect(getToken()).toBe('abc');
  });
});

describe('token scope', () => {
  it('keeps the session when a skipAuth request is rejected (wrong password)', async () => {
    setToken('abc');
    const listener = listen();
    const adapter = (config: InternalAxiosRequestConfig) => {
      expect(config.headers.Authorization).toBeUndefined();
      return fail(401, unauthorized)(config);
    };
    await expect(client.post('/auth/login', {}, { adapter, skipAuth: true })).rejects.toThrow();
    expect(getToken()).toBe('abc');
    expect(listener).not.toHaveBeenCalled();
  });

  it('keeps absolute URLs under the API base URL', () => {
    const uri = client.getUri({ url: 'http://evil.test/x' });
    expect(uri.startsWith('http://api.test/api')).toBe(true);
  });
});
