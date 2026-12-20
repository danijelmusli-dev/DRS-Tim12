import axios, { isAxiosError, type AxiosInstance } from 'axios';
import { clearToken, getToken } from '../../features/auth/tokenStorage';
import { getRuntimeConfig } from '../config';
import { toApiError } from './errors';

/** Long enough for a 5 MB image upload on a slow network. */
const REQUEST_TIMEOUT_MS = 30_000;

declare module 'axios' {
  interface AxiosRequestConfig {
    /** For login and similar calls: no token is sent, so a 401 does not end the session. */
    skipAuth?: boolean;
  }
}

type UnauthorizedListener = (requestUrl: string | undefined) => void;
const unauthorizedListeners = new Set<UnauthorizedListener>();

/**
 * Subscribe to "the server rejected our token". The listener gets the URL of the rejected request,
 * as it was passed to the client. Returns the unsubscribe function.
 */
export function onUnauthorized(listener: UnauthorizedListener): () => void {
  unauthorizedListeners.add(listener);
  return () => {
    unauthorizedListeners.delete(listener);
  };
}

/**
 * Ends the session only when the rejected request carried the current token, so that wrong
 * login credentials or a late response for an old token do not log the user out.
 */
function endSessionIfRejected(error: unknown): void {
  if (!isAxiosError(error) || error.response?.status !== 401) return;
  const token = getToken();
  if (!token || error.config?.headers.Authorization !== `Bearer ${token}`) return;
  clearToken();
  unauthorizedListeners.forEach((listener) => listener(error.config?.url));
}

export function createApiClient(baseURL: string): AxiosInstance {
  const client = axios.create({
    baseURL,
    timeout: REQUEST_TIMEOUT_MS,
    // An absolute URL (e.g. taken from response data) must not receive the token.
    allowAbsoluteUrls: false,
  });

  client.interceptors.request.use((config) => {
    const token = config.skipAuth ? null : getToken();
    if (token) config.headers.set('Authorization', `Bearer ${token}`);
    return config;
  });

  client.interceptors.response.use(
    (response) => response,
    async (error: unknown) => {
      endSessionIfRejected(error);
      throw await toApiError(error);
    },
  );

  return client;
}

export const apiClient = createApiClient(getRuntimeConfig().API_URL);
