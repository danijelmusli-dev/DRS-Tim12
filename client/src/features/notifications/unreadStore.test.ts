import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fetchUnreadCount } from './notificationsApi';
import {
  RECENT_REQUEST_MS,
  applyCount,
  beginRequest,
  bindOwner,
  getUnreadCount,
  loadUnreadCount,
  resetUnreadStore,
  wasRequestedRecently,
} from './unreadStore';
import { deferred } from './testUtils';

vi.mock('./notificationsApi', () => ({ fetchUnreadCount: vi.fn() }));

beforeEach(() => {
  resetUnreadStore();
  vi.mocked(fetchUnreadCount).mockReset();
  bindOwner(1);
});

describe('unread store ordering', () => {
  it('an older answer does not overwrite a newer one', () => {
    const older = beginRequest();
    const newer = beginRequest();
    expect(applyCount(5, newer)).toBe(true);
    expect(applyCount(9, older)).toBe(false);
    expect(getUnreadCount()).toBe(5);
  });

  it('an event is newer than a request that started before it', () => {
    const request = beginRequest();
    applyCount(7); // event
    expect(applyCount(2, request)).toBe(false);
    expect(getUnreadCount()).toBe(7);
  });

  it('a request that started after an event wins', () => {
    applyCount(7);
    expect(applyCount(2, beginRequest())).toBe(true);
    expect(getUnreadCount()).toBe(2);
  });

  it('ignores values that are not a count', () => {
    applyCount(3);
    for (const bad of [-1, 1.5, '4', null, undefined, NaN]) expect(applyCount(bad)).toBe(false);
    expect(getUnreadCount()).toBe(3);
  });

  it('a new owner empties the store and drops answers on their way', () => {
    const request = beginRequest();
    applyCount(4);
    bindOwner(2);
    expect(getUnreadCount()).toBeNull();
    expect(applyCount(9, request)).toBe(false);
    expect(getUnreadCount()).toBeNull();
  });

  it('binding the same owner again keeps the count', () => {
    applyCount(4);
    bindOwner(1);
    expect(getUnreadCount()).toBe(4);
  });
});

describe('loadUnreadCount', () => {
  it('shares one request between callers', async () => {
    vi.mocked(fetchUnreadCount).mockResolvedValue(3);
    await Promise.all([loadUnreadCount(), loadUnreadCount()]);
    expect(fetchUnreadCount).toHaveBeenCalledTimes(1);
    expect(getUnreadCount()).toBe(3);
  });

  it('keeps the count unknown (not zero) when the request fails', async () => {
    vi.mocked(fetchUnreadCount).mockRejectedValue(new Error('down'));
    await loadUnreadCount();
    expect(getUnreadCount()).toBeNull();
  });

  it('keeps the last known count when a later request fails', async () => {
    applyCount(6);
    vi.mocked(fetchUnreadCount).mockRejectedValue(new Error('down'));
    await loadUnreadCount();
    expect(getUnreadCount()).toBe(6);
  });

  it('drops the answer for the previous owner', async () => {
    const late = deferred<number>();
    vi.mocked(fetchUnreadCount).mockReturnValueOnce(late.promise);
    const pending = loadUnreadCount();
    bindOwner(2);
    late.resolve(9);
    await pending;
    expect(getUnreadCount()).toBeNull();
  });

  it('a new owner starts its own request even while the old one is running', async () => {
    const late = deferred<number>();
    vi.mocked(fetchUnreadCount).mockReturnValueOnce(late.promise).mockResolvedValueOnce(0);
    void loadUnreadCount();
    bindOwner(2);
    await loadUnreadCount();
    late.resolve(9);
    await late.promise;
    expect(fetchUnreadCount).toHaveBeenCalledTimes(2);
    expect(getUnreadCount()).toBe(0);
  });
});

describe('wasRequestedRecently', () => {
  it('is not set by tickets of other requests (marking as read)', () => {
    beginRequest();
    expect(wasRequestedRecently()).toBe(false);
  });

  it('is true right after a request and false later', () => {
    vi.useFakeTimers();
    vi.mocked(fetchUnreadCount).mockResolvedValue(0);
    void loadUnreadCount();
    expect(wasRequestedRecently()).toBe(true);
    vi.advanceTimersByTime(RECENT_REQUEST_MS + 1);
    expect(wasRequestedRecently()).toBe(false);
    vi.useRealTimers();
  });
});
