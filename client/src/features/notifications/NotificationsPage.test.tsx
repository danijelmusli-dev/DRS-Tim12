import { act, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '../../app/api/errors';
import { hiker } from '../auth/testUtils';
import { NotificationBell } from './NotificationBell';
import { NotificationsPage } from './NotificationsPage';
import {
  fetchNotifications,
  fetchUnreadCount,
  markAllNotificationsRead,
  markNotificationRead,
  type NotificationsPage as Loaded,
} from './notificationsApi';
import { emitSocketConnect, emitSocketEvent } from './socketMock';
import { deferred, makeItem, mount, otherHiker } from './testUtils';
import { resetUnreadStore } from './unreadStore';

vi.mock('../../realtime', async () => (await import('./socketMock')).realtimeMock);
vi.mock('./notificationsApi', async (importOriginal) => ({
  ...(await importOriginal<typeof import('./notificationsApi')>()),
  fetchNotifications: vi.fn(),
  fetchUnreadCount: vi.fn(),
  markNotificationRead: vi.fn(),
  markAllNotificationsRead: vi.fn(),
}));

const routes = [
  { path: '/', element: <NotificationBell /> },
  { path: '/notifications', element: <NotificationsPage /> },
  { path: '/trails/:id', element: <p>trail page</p> },
];
const flush = () => act(async () => undefined);

function loaded(items = [makeItem(1)], over: Partial<Loaded> = {}): Loaded {
  return {
    items,
    unreadCount: items.filter((item) => !item.is_read).length,
    meta: { page: 1, per_page: 10, total: items.length, pages: 1 },
    ...over,
  };
}

function open(user = hiker) {
  return mount(routes, '/notifications', user);
}

beforeEach(() => {
  resetUnreadStore();
  vi.mocked(fetchNotifications).mockReset();
  vi.mocked(fetchUnreadCount).mockReset().mockResolvedValue(0);
  vi.mocked(markNotificationRead).mockReset();
  vi.mocked(markAllNotificationsRead).mockReset();
});

afterEach(() => {
  vi.useRealTimers();
});

describe('list', () => {
  it('shows the notifications in the order of the server, unread ones marked with a word', async () => {
    vi.mocked(fetchNotifications).mockResolvedValue(
      loaded([
        makeItem(2, { message: 'Novija' }),
        makeItem(1, { message: 'Starija', is_read: true }),
      ]),
    );
    open();
    expect(screen.getByRole('status')).toHaveTextContent('Učitavanje');
    const items = await screen.findAllByRole('listitem');
    expect(items.map((item) => item.textContent)).toEqual([
      expect.stringContaining('Novija'),
      expect.stringContaining('Starija'),
    ]);
    expect(within(items[0]!).getByText('Novo')).toBeInTheDocument();
    expect(within(items[1]!).queryByText('Novo')).not.toBeInTheDocument();
    expect(
      within(items[1]!).queryByRole('button', { name: 'Označi kao pročitano' }),
    ).not.toBeInTheDocument();
    expect(fetchNotifications).toHaveBeenCalledWith({ page: 1, unreadOnly: false });
  });

  it('shows the time in a local format and a link to the trail only when there is a trail', async () => {
    vi.mocked(fetchNotifications).mockResolvedValue(
      loaded([
        makeItem(1, { trail_id: 42 }),
        makeItem(2, { trail_id: null, created_at: 'not a date' }),
      ]),
    );
    open();
    const items = await screen.findAllByRole('listitem');
    expect(within(items[0]!).getByRole('link', { name: 'Otvori stazu' })).toHaveAttribute(
      'href',
      '/trails/42',
    );
    expect(items[0]!.querySelector('time')).toHaveAttribute('dateTime', '2026-12-10T12:30:00Z');
    expect(items[0]!.querySelector('time')).toHaveTextContent(/2026/);
    expect(within(items[1]!).queryByRole('link')).not.toBeInTheDocument();
    expect(items[1]!.querySelector('time')).toHaveTextContent('—');
  });

  it('renders a message with HTML as text', async () => {
    const html = '<img src=x onerror="alert(1)"><b>podebljano</b>';
    vi.mocked(fetchNotifications).mockResolvedValue(
      loaded([makeItem(1, { message: html, payload: {} })]),
    );
    open();
    expect(await screen.findByText(html, { exact: false })).toBeInTheDocument();
    expect(document.querySelector('.notification img, .notification b')).toBeNull();
  });

  it('copes with an odd payload', async () => {
    const odd = makeItem(1, { payload: null as unknown as Record<string, unknown> });
    vi.mocked(fetchNotifications).mockResolvedValue(loaded([odd]));
    open();
    expect(await screen.findByText('Poruka 1', { exact: false })).toBeInTheDocument();
  });

  it('says so when there are no notifications', async () => {
    vi.mocked(fetchNotifications).mockResolvedValue(loaded([]));
    open();
    expect(await screen.findByText('Nemate obaveštenja.')).toBeInTheDocument();
  });

  it('shows an error and retries', async () => {
    const user = userEvent.setup();
    vi.mocked(fetchNotifications)
      .mockRejectedValueOnce(new ApiError(500, 'INTERNAL_ERROR', 'Greška na serveru.'))
      .mockResolvedValueOnce(loaded());
    open();
    expect(await screen.findByRole('alert')).toHaveTextContent('Greška na serveru.');
    await user.click(screen.getByRole('button', { name: 'Pokušaj ponovo' }));
    expect(await screen.findByText('Poruka 1', { exact: false })).toBeInTheDocument();
  });

  it('refreshes the list when a notification arrives', async () => {
    vi.mocked(fetchNotifications)
      .mockResolvedValueOnce(loaded([makeItem(1)]))
      .mockResolvedValueOnce(loaded([makeItem(2), makeItem(1)]));
    open();
    await screen.findByText('Poruka 1', { exact: false });
    emitSocketEvent('notification.created', { unread_count: 2 });
    expect(await screen.findByText('Poruka 2', { exact: false })).toBeInTheDocument();
  });
});

describe('paging and filter', () => {
  it('asks for the next page', async () => {
    const user = userEvent.setup();
    vi.mocked(fetchNotifications)
      .mockResolvedValueOnce(
        loaded([makeItem(1)], { meta: { page: 1, per_page: 10, total: 11, pages: 2 } }),
      )
      .mockResolvedValueOnce(
        loaded([makeItem(11)], { meta: { page: 2, per_page: 10, total: 11, pages: 2 } }),
      );
    open();
    await screen.findByText('Poruka 1', { exact: false });
    await user.click(screen.getByRole('button', { name: 'Sledeća' }));
    expect(await screen.findByText('Poruka 11', { exact: false })).toBeInTheDocument();
    expect(fetchNotifications).toHaveBeenLastCalledWith({ page: 2, unreadOnly: false });
  });

  it('the unread filter goes back to page 1', async () => {
    const user = userEvent.setup();
    vi.mocked(fetchNotifications)
      .mockResolvedValueOnce(
        loaded([makeItem(1)], { meta: { page: 1, per_page: 10, total: 11, pages: 2 } }),
      )
      .mockResolvedValueOnce(
        loaded([makeItem(11)], { meta: { page: 2, per_page: 10, total: 11, pages: 2 } }),
      )
      .mockResolvedValueOnce(loaded([]));
    open();
    await screen.findByText('Poruka 1', { exact: false });
    await user.click(screen.getByRole('button', { name: 'Sledeća' }));
    await screen.findByText('Poruka 11', { exact: false });
    await user.click(screen.getByRole('checkbox', { name: 'Samo nepročitana' }));
    expect(await screen.findByText('Nema nepročitanih obaveštenja.')).toBeInTheDocument();
    expect(fetchNotifications).toHaveBeenLastCalledWith({ page: 1, unreadOnly: true });
  });

  it('an old list answer does not overwrite the page or filter chosen afterwards', async () => {
    const user = userEvent.setup();
    const slow = deferred<Loaded>();
    vi.mocked(fetchNotifications)
      .mockReturnValueOnce(slow.promise)
      .mockResolvedValueOnce(loaded([makeItem(5, { message: 'Filtrirano' })]));
    open();
    await user.click(screen.getByRole('checkbox', { name: 'Samo nepročitana' }));
    expect(await screen.findByText('Filtrirano', { exact: false })).toBeInTheDocument();
    slow.resolve(loaded([makeItem(1, { message: 'Zakasnelo' })]));
    await flush();
    expect(screen.queryByText('Zakasnelo', { exact: false })).not.toBeInTheDocument();
    expect(screen.getByText('Filtrirano', { exact: false })).toBeInTheDocument();
  });

  it('after marking the last item of the last page in the unread filter, goes back instead of an empty page', async () => {
    const user = userEvent.setup();
    vi.mocked(fetchNotifications)
      // page 1 with the filter on (2 pages), then page 2 with a single item
      .mockResolvedValueOnce(
        loaded([makeItem(1)], {
          meta: { page: 1, per_page: 10, total: 11, pages: 2 },
          unreadCount: 11,
        }),
      )
      .mockResolvedValueOnce(
        loaded([makeItem(11)], {
          meta: { page: 2, per_page: 10, total: 11, pages: 2 },
          unreadCount: 11,
        }),
      )
      // after the PATCH page 2 is empty and only one page is left
      .mockResolvedValueOnce(
        loaded([], { meta: { page: 2, per_page: 10, total: 10, pages: 1 }, unreadCount: 10 }),
      )
      .mockResolvedValueOnce(
        loaded([makeItem(1)], {
          meta: { page: 1, per_page: 10, total: 10, pages: 1 },
          unreadCount: 10,
        }),
      );
    vi.mocked(markNotificationRead).mockResolvedValue({
      notification: makeItem(11, { is_read: true }),
      unreadCount: 10,
    });
    open();
    await screen.findByText('Poruka 1', { exact: false });
    await user.click(screen.getByRole('button', { name: 'Sledeća' }));
    await screen.findByText('Poruka 11', { exact: false });
    await user.click(screen.getByRole('button', { name: 'Označi kao pročitano' }));
    expect(await screen.findByText('Poruka 1', { exact: false })).toBeInTheDocument();
    expect(fetchNotifications).toHaveBeenLastCalledWith({ page: 1, unreadOnly: false });
    expect(screen.queryByText(/Strana 2 od 1/)).not.toBeInTheDocument();
  });
});

describe('marking as read', () => {
  it('marks one, disables its button meanwhile, and keeps bell and page on the same count', async () => {
    const user = userEvent.setup();
    const patch = deferred<Awaited<ReturnType<typeof markNotificationRead>>>();
    vi.mocked(markNotificationRead).mockReturnValue(patch.promise);
    vi.mocked(fetchUnreadCount).mockResolvedValue(2);
    vi.mocked(fetchNotifications)
      .mockResolvedValueOnce(loaded([makeItem(1), makeItem(2)], { unreadCount: 2 }))
      .mockResolvedValueOnce(
        loaded([makeItem(1, { is_read: true }), makeItem(2)], { unreadCount: 1 }),
      );
    const view = mount(
      [
        {
          path: '/',
          element: (
            <>
              <NotificationBell />
              <NotificationsPage />
            </>
          ),
        },
      ],
      '/',
      hiker,
    );
    await screen.findByText('Poruka 1', { exact: false });
    expect(screen.getByRole('link', { name: 'Obaveštenja, 2 nepročitana' })).toBeInTheDocument();
    const [first] = screen.getAllByRole('button', { name: 'Označi kao pročitano' });
    await user.click(first!);
    expect(first).toBeDisabled();
    patch.resolve({ notification: makeItem(1, { is_read: true }), unreadCount: 1 });
    await waitFor(() =>
      expect(screen.getByRole('link', { name: 'Obaveštenja, 1 nepročitano' })).toBeInTheDocument(),
    );
    expect(markNotificationRead).toHaveBeenCalledWith(1);
    expect(await screen.findAllByRole('button', { name: 'Označi kao pročitano' })).toHaveLength(1);
    view.unmount();
  });

  it('marks all', async () => {
    const user = userEvent.setup();
    vi.mocked(fetchNotifications)
      .mockResolvedValueOnce(loaded([makeItem(1), makeItem(2)]))
      .mockResolvedValueOnce(
        loaded([makeItem(1, { is_read: true }), makeItem(2, { is_read: true })]),
      );
    vi.mocked(markAllNotificationsRead).mockResolvedValue({ updated: 2, unreadCount: 0 });
    open();
    await screen.findByText('Poruka 1', { exact: false });
    await user.click(screen.getByRole('button', { name: 'Označi sve kao pročitano' }));
    await waitFor(() =>
      expect(
        screen.queryByRole('button', { name: 'Označi kao pročitano' }),
      ).not.toBeInTheDocument(),
    );
    expect(screen.getByRole('button', { name: 'Označi sve kao pročitano' })).toBeDisabled();
    expect(markAllNotificationsRead).toHaveBeenCalledTimes(1);
  });

  it('on 404 shows a message and refreshes the list', async () => {
    const user = userEvent.setup();
    vi.mocked(fetchNotifications)
      .mockResolvedValueOnce(loaded([makeItem(1)]))
      .mockResolvedValueOnce(loaded([]));
    vi.mocked(markNotificationRead).mockRejectedValue(new ApiError(404, 'NOT_FOUND', 'x'));
    open();
    await screen.findByText('Poruka 1', { exact: false });
    await user.click(screen.getByRole('button', { name: 'Označi kao pročitano' }));
    expect(
      await screen.findByText('Obaveštenje više ne postoji. Lista je osvežena.'),
    ).toBeInTheDocument();
    expect(await screen.findByText('Nemate obaveštenja.')).toBeInTheDocument();
  });

  it('opening the trail from an unread notification marks it read', async () => {
    const user = userEvent.setup();
    vi.mocked(fetchNotifications).mockResolvedValue(
      loaded([makeItem(1), makeItem(2, { is_read: true })]),
    );
    vi.mocked(markNotificationRead).mockResolvedValue({
      notification: makeItem(1, { is_read: true }),
      unreadCount: 0,
    });
    open();
    const links = await screen.findAllByRole('link', { name: 'Otvori stazu' });
    await user.click(links[0]!);
    expect(markNotificationRead).toHaveBeenCalledWith(1);
    expect(await screen.findByText('trail page')).toBeInTheDocument();
    expect(markNotificationRead).toHaveBeenCalledTimes(1);
  });

  it('does not mark an already read notification when its link is opened', async () => {
    const user = userEvent.setup();
    vi.mocked(fetchNotifications).mockResolvedValue(loaded([makeItem(2, { is_read: true })]));
    open();
    await user.click(await screen.findByRole('link', { name: 'Otvori stazu' }));
    expect(markNotificationRead).not.toHaveBeenCalled();
  });
});

describe('reconnect', () => {
  it('reloads the list and the count with the bell mounted too (each reloads on its own)', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    vi.mocked(fetchUnreadCount).mockResolvedValue(1);
    vi.mocked(fetchNotifications)
      .mockResolvedValueOnce(loaded([makeItem(1)]))
      .mockResolvedValueOnce(loaded([makeItem(2), makeItem(1)], { unreadCount: 2 }));
    mount(
      [
        {
          path: '/',
          element: (
            <>
              <NotificationBell />
              <NotificationsPage />
            </>
          ),
        },
      ],
      '/',
      hiker,
    );
    await screen.findByText('Poruka 1', { exact: false });
    await act(async () => {
      vi.advanceTimersByTime(3_000);
    });
    vi.mocked(fetchUnreadCount).mockResolvedValue(2);
    emitSocketConnect();
    expect(await screen.findByText('Poruka 2', { exact: false })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Obaveštenja, 2 nepročitana' })).toBeInTheDocument();
    vi.useRealTimers();
  });

  it('marking as read does not make the next reconnect skip its reload', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    vi.mocked(fetchNotifications).mockResolvedValue(loaded([makeItem(1)]));
    vi.mocked(markNotificationRead).mockResolvedValue({
      notification: makeItem(1, { is_read: true }),
      unreadCount: 0,
    });
    open();
    await screen.findByText('Poruka 1', { exact: false });
    await act(async () => {
      vi.advanceTimersByTime(3_000);
    });
    await user.click(screen.getByRole('button', { name: 'Označi kao pročitano' }));
    await flush();
    const calls = vi.mocked(fetchNotifications).mock.calls.length;
    await act(async () => {
      vi.advanceTimersByTime(3_000);
    });
    emitSocketConnect();
    await flush();
    expect(vi.mocked(fetchNotifications).mock.calls.length).toBe(calls + 1);
    vi.useRealTimers();
  });
});

describe('odd server answers', () => {
  it('shows the empty state, not a spinner, when an empty page comes back with inconsistent meta', async () => {
    const user = userEvent.setup();
    vi.mocked(fetchNotifications)
      .mockResolvedValueOnce(
        loaded([makeItem(1)], { meta: { page: 1, per_page: 10, total: 11, pages: 2 } }),
      )
      .mockResolvedValueOnce(loaded([], { meta: { page: 2, per_page: 10, total: 11, pages: 2 } }));
    open();
    await screen.findByText('Poruka 1', { exact: false });
    await user.click(screen.getByRole('button', { name: 'Sledeća' }));
    expect(await screen.findByText('Nemate obaveštenja.')).toBeInTheDocument();
  });
});

describe('account switch', () => {
  it('shows nothing of the previous user to the next one', async () => {
    const late = deferred<Loaded>();
    vi.mocked(fetchNotifications)
      .mockReturnValueOnce(late.promise)
      .mockResolvedValueOnce(loaded([makeItem(7, { message: 'Za Anu' })]));
    const view = open(hiker);
    view.rerenderAs(otherHiker);
    expect(await screen.findByText('Za Anu', { exact: false })).toBeInTheDocument();
    late.resolve(loaded([makeItem(1, { message: 'Za Marka' })]));
    await flush();
    expect(screen.queryByText('Za Marka', { exact: false })).not.toBeInTheDocument();
  });
});
