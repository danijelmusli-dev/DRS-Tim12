import { act, screen } from '@testing-library/react';
import { StrictMode } from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { hiker } from '../auth/testUtils';
import { NotificationBell } from './NotificationBell';
import { fetchUnreadCount } from './notificationsApi';
import { emitSocketConnect, emitSocketEvent, listenerCount } from './socketMock';
import { deferred, mount, otherHiker } from './testUtils';
import { RECENT_REQUEST_MS, getUnreadCount, resetUnreadStore, useUnreadCount } from './unreadStore';

vi.mock('../../realtime', async () => (await import('./socketMock')).realtimeMock);
vi.mock('./notificationsApi', () => ({ fetchUnreadCount: vi.fn() }));

const routes = [{ path: '/', element: <NotificationBell /> }];
const flush = () => act(async () => undefined);

beforeEach(() => {
  resetUnreadStore();
  vi.mocked(fetchUnreadCount).mockReset();
});
afterEach(() => {
  vi.useRealTimers();
});

describe('NotificationBell', () => {
  it('is hidden for a visitor and does not call the server', async () => {
    mount(routes, '/', null);
    await flush();
    expect(screen.queryByRole('link')).not.toBeInTheDocument();
    expect(fetchUnreadCount).not.toHaveBeenCalled();
  });

  it('links to the notifications page, without a badge for 0', async () => {
    vi.mocked(fetchUnreadCount).mockResolvedValue(0);
    mount(routes, '/', hiker);
    await flush();
    const link = screen.getByRole('link', { name: 'Obaveštenja' });
    expect(link).toHaveAttribute('href', '/notifications');
    expect(link).toHaveTextContent('');
  });

  it('shows the count with an accessible name that holds the number', async () => {
    vi.mocked(fetchUnreadCount).mockResolvedValue(3);
    mount(routes, '/', hiker);
    await flush();
    const link = screen.getByRole('link', { name: 'Obaveštenja, 3 nepročitana' });
    expect(link).toHaveTextContent('3');
  });

  it('shows 99+ above 99 and keeps the real number in the name', async () => {
    vi.mocked(fetchUnreadCount).mockResolvedValue(150);
    mount(routes, '/', hiker);
    await flush();
    const link = screen.getByRole('link', { name: 'Obaveštenja, 150 nepročitanih' });
    expect(link).toHaveTextContent('99+');
  });

  it('follows notification.created with the count of the event, not +1', async () => {
    vi.mocked(fetchUnreadCount).mockResolvedValue(2);
    mount(routes, '/', hiker);
    await flush();
    emitSocketEvent('notification.created', { notification: {}, unread_count: 9 });
    expect(screen.getByRole('link', { name: 'Obaveštenja, 9 nepročitanih' })).toBeInTheDocument();
    emitSocketEvent('notification.created', { notification: {}, unread_count: 'x' });
    expect(screen.getByRole('link', { name: 'Obaveštenja, 9 nepročitanih' })).toBeInTheDocument();
  });

  it('does not show a false zero when the server fails, and recovers later', async () => {
    vi.mocked(fetchUnreadCount).mockRejectedValue(new Error('down'));
    mount(routes, '/', hiker);
    await flush();
    expect(screen.getByRole('link', { name: 'Obaveštenja' })).toBeInTheDocument();
    expect(getUnreadCount()).toBeNull();
    emitSocketEvent('notification.created', { unread_count: 1 });
    expect(screen.getByRole('link', { name: 'Obaveštenja, 1 nepročitano' })).toBeInTheDocument();
  });

  it('shows the count even when the socket never connects', async () => {
    vi.mocked(fetchUnreadCount).mockResolvedValue(4);
    mount(routes, '/', hiker);
    await flush();
    expect(screen.getByRole('link', { name: 'Obaveštenja, 4 nepročitana' })).toBeInTheDocument();
  });

  it('reloads after a reconnect, but not right after the first load', async () => {
    vi.useFakeTimers();
    vi.mocked(fetchUnreadCount).mockResolvedValue(1);
    mount(routes, '/', hiker);
    await flush();
    emitSocketConnect(); // first connect, moments after the load
    await flush();
    expect(fetchUnreadCount).toHaveBeenCalledTimes(1);
    vi.advanceTimersByTime(RECENT_REQUEST_MS + 1);
    vi.mocked(fetchUnreadCount).mockResolvedValue(5);
    emitSocketConnect(); // a reconnect later: events were missed
    await flush();
    expect(fetchUnreadCount).toHaveBeenCalledTimes(2);
    expect(screen.getByRole('link', { name: 'Obaveštenja, 5 nepročitanih' })).toBeInTheDocument();
  });

  it('makes one request and no duplicate listeners in StrictMode', async () => {
    vi.mocked(fetchUnreadCount).mockResolvedValue(2);
    const before = listenerCount();
    const view = mount(routes, '/', hiker, (node) => <StrictMode>{node}</StrictMode>);
    await flush();
    expect(fetchUnreadCount).toHaveBeenCalledTimes(1);
    expect(listenerCount() - before).toBe(2); // one event handler, one connect handler
    view.unmount();
    expect(listenerCount()).toBe(before);
  });

  it('an old answer does not overwrite a newer count from an event', async () => {
    const first = deferred<number>();
    vi.mocked(fetchUnreadCount).mockReturnValueOnce(first.promise);
    mount(routes, '/', hiker);
    await flush();
    emitSocketEvent('notification.created', { unread_count: 7 });
    first.resolve(2);
    await flush();
    expect(screen.getByRole('link', { name: 'Obaveštenja, 7 nepročitanih' })).toBeInTheDocument();
  });

  it('logout empties the count; a late answer for the old user and the next user see nothing of it', async () => {
    const late = deferred<number>();
    vi.mocked(fetchUnreadCount).mockReturnValueOnce(late.promise).mockResolvedValue(0);
    const view = mount(routes, '/', hiker);
    await flush();
    view.rerenderAs(null);
    await flush();
    expect(screen.queryByRole('link')).not.toBeInTheDocument();
    view.rerenderAs(otherHiker);
    await flush();
    late.resolve(9); // the answer of the first user arrives last
    await flush();
    expect(screen.getByRole('link', { name: 'Obaveštenja' })).toBeInTheDocument();
    expect(getUnreadCount()).toBe(0);
  });

  it("never renders the previous user's count for the new user, not even for one render", async () => {
    vi.mocked(fetchUnreadCount)
      .mockResolvedValueOnce(5)
      .mockReturnValueOnce(new Promise(() => undefined));
    const rendered: Array<number | null> = [];
    function Probe() {
      rendered.push(useUnreadCount());
      return null;
    }
    const view = mount(
      [
        {
          path: '/',
          element: (
            <>
              <NotificationBell />
              <Probe />
            </>
          ),
        },
      ],
      '/',
      hiker,
    );
    await flush();
    expect(rendered.at(-1)).toBe(5);
    rendered.length = 0;
    view.rerenderAs(otherHiker);
    expect(rendered.length).toBeGreaterThan(0);
    expect(rendered).not.toContain(5);
  });

  it('switching users directly drops the previous count at once', async () => {
    vi.mocked(fetchUnreadCount).mockResolvedValueOnce(5).mockResolvedValueOnce(0);
    const view = mount(routes, '/', hiker);
    await flush();
    expect(screen.getByRole('link', { name: 'Obaveštenja, 5 nepročitanih' })).toBeInTheDocument();
    view.rerenderAs(otherHiker);
    await flush();
    expect(screen.getByRole('link', { name: 'Obaveštenja' })).toBeInTheDocument();
  });
});
