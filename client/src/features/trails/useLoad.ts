import { useEffect, useState } from 'react';
import { ApiError, UNKNOWN_MESSAGE } from '../../app/api/errors';

interface Loaded<T> {
  token: string;
  data?: T;
  error?: unknown;
}

export interface LoadResult<T> {
  data: T | undefined;
  error: unknown;
  /** True from the moment `key` changes until the new data (or error) arrives. */
  isLoading: boolean;
  reload: () => void;
}

/**
 * Loads data when `key` changes (pass a memoized `load` that depends on the same values) and ignores answers
 * that arrive after the key changed or the component left.
 */
export function useLoad<T>(key: string, load: (signal: AbortSignal) => Promise<T>): LoadResult<T> {
  const [attempt, setAttempt] = useState(0);
  const [loaded, setLoaded] = useState<Loaded<T> | null>(null);
  const token = `${key}#${attempt}`;

  useEffect(() => {
    const controller = new AbortController();
    load(controller.signal).then(
      (data) => {
        if (!controller.signal.aborted) setLoaded({ token, data });
      },
      (error: unknown) => {
        if (!controller.signal.aborted) setLoaded({ token, error });
      },
    );
    return () => {
      controller.abort();
    };
  }, [token, load]);

  const current = loaded?.token === token ? loaded : null;
  return {
    data: current?.data,
    error: current?.error,
    isLoading: current === null,
    reload: () => {
      setAttempt((value) => value + 1);
    },
  };
}

/** The message to show for a failed request. */
export function errorMessage(error: unknown): string {
  return error instanceof ApiError ? error.message : UNKNOWN_MESSAGE;
}

export function isNotFound(error: unknown): boolean {
  return error instanceof ApiError && error.status === 404;
}
