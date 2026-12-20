import { render, screen } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import { apiClient, ApiError } from './api';
import { HealthStatus } from './HealthStatus';

afterEach(() => vi.restoreAllMocks());

it('shows the database and Redis state reported by the Engine', async () => {
  const get = vi
    .spyOn(apiClient, 'get')
    .mockResolvedValue({ data: { data: { db: 'ok', redis: 'ok' } } });
  render(<HealthStatus />);
  expect(await screen.findByText('Server: db: ok · redis: ok')).toBeInTheDocument();
  expect(get).toHaveBeenCalledWith('/health', expect.objectContaining({ skipAuth: true }));
});

it('says the server is unavailable when the check fails', async () => {
  vi.spyOn(apiClient, 'get').mockRejectedValue(
    new ApiError(503, 'SERVICE_UNAVAILABLE', 'Service unavailable.'),
  );
  render(<HealthStatus />);
  expect(await screen.findByText('Server: nije dostupan')).toBeInTheDocument();
});

it('does not trust an answer that is not the health envelope', async () => {
  vi.spyOn(apiClient, 'get').mockResolvedValue({ data: '<!doctype html>' });
  render(<HealthStatus />);
  expect(await screen.findByText('Server: nije dostupan')).toBeInTheDocument();
});

it('cancels the request when it is removed from the page', () => {
  const get = vi.spyOn(apiClient, 'get').mockReturnValue(new Promise(() => {}));
  const { unmount } = render(<HealthStatus />);
  unmount();
  expect(get.mock.calls[0]?.[1]?.signal?.aborted).toBe(true);
});
