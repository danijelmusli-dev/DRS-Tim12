import { act, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { useCallback } from 'react';
import { describe, expect, it, vi } from 'vitest';
import { ApiError } from '../../app/api/errors';
import { errorMessage, isNotFound, useLoad } from './useLoad';

type Resolver = (value: string) => void;

function Probe({
  id,
  load,
}: {
  id: string;
  load: (id: string, signal: AbortSignal) => Promise<string>;
}) {
  const loader = useCallback((signal: AbortSignal) => load(id, signal), [id, load]);
  const result = useLoad(`item:${id}`, loader);
  return (
    <div>
      <p data-testid="state">
        {result.isLoading ? 'loading' : result.error ? 'failed' : `data:${result.data ?? ''}`}
      </p>
      <button
        type="button"
        onClick={() => {
          result.reload();
        }}
      >
        reload
      </button>
    </div>
  );
}

describe('useLoad', () => {
  it('ignores an answer that arrives after the key changed', async () => {
    const pending = new Map<string, Resolver>();
    const load = vi.fn((id: string) => new Promise<string>((resolve) => pending.set(id, resolve)));
    const { rerender } = render(<Probe id="a" load={load} />);
    rerender(<Probe id="b" load={load} />);
    expect(screen.getByTestId('state')).toHaveTextContent('loading');
    await act(async () => {
      pending.get('b')?.('B');
      await Promise.resolve();
    });
    await waitFor(() => {
      expect(screen.getByTestId('state')).toHaveTextContent('data:B');
    });
    await act(async () => {
      pending.get('a')?.('A'); // the late answer of the first key
      await Promise.resolve();
    });
    expect(screen.getByTestId('state')).toHaveTextContent('data:B');
  });

  it('aborts the request of the previous key and of an unmounted component', () => {
    const signals: AbortSignal[] = [];
    const load = (_id: string, signal: AbortSignal) => {
      signals.push(signal);
      return new Promise<string>(() => undefined);
    };
    const { rerender, unmount } = render(<Probe id="a" load={load} />);
    rerender(<Probe id="b" load={load} />);
    expect(signals[0]?.aborted).toBe(true);
    expect(signals[1]?.aborted).toBe(false);
    unmount();
    expect(signals[1]?.aborted).toBe(true);
  });

  it('shows the error and loads again on reload', async () => {
    const load = vi
      .fn<(id: string) => Promise<string>>()
      .mockRejectedValueOnce(new Error('offline'))
      .mockResolvedValue('ok');
    render(<Probe id="a" load={load} />);
    await waitFor(() => {
      expect(screen.getByTestId('state')).toHaveTextContent('failed');
    });
    await userEvent.setup().click(screen.getByRole('button', { name: 'reload' }));
    await waitFor(() => {
      expect(screen.getByTestId('state')).toHaveTextContent('data:ok');
    });
    expect(load).toHaveBeenCalledTimes(2);
  });
});

describe('error helpers', () => {
  it('uses the API message and a generic text for anything else', () => {
    expect(errorMessage(new ApiError(500, 'X', 'Greška na serveru.'))).toBe('Greška na serveru.');
    expect(errorMessage(new Error('boom'))).toMatch(/Došlo je do greške/);
  });

  it('recognises a 404', () => {
    expect(isNotFound(new ApiError(404, 'NOT_FOUND', 'x'))).toBe(true);
    expect(isNotFound(new ApiError(403, 'FORBIDDEN', 'x'))).toBe(false);
    expect(isNotFound(new Error('x'))).toBe(false);
  });
});
