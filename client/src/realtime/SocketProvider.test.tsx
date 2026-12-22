import { act, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { StrictMode, useState, type ReactNode } from 'react';
import { AxiosError, AxiosHeaders, type AxiosAdapter } from 'axios';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { apiClient } from '../app/api';
import { AuthProvider } from '../features/auth/AuthProvider';
import { AuthContext, loggedOutValue, type AuthContextValue } from '../features/auth/AuthContext';
import { clearToken, getToken, setToken } from '../features/auth/tokenStorage';
import { hiker } from '../features/auth/testUtils';
import { useAuth } from '../features/auth/useAuth';
import type { NotificationCreatedPayload } from './events';
import { useOnSocketConnect, useSocketEvent, useTrailRoom } from './hooks';
import { MAX_VISIBLE_TOASTS, TOAST_DURATION_MS } from './NotificationToasts';
import { RECONNECT_BASE_DELAY_MS } from './SocketClient';
import { SocketProvider } from './SocketProvider';
import { createFakeConnector } from './testUtils';

const fake = vi.hoisted(() => ({
  current: null as null | ReturnType<typeof import('./testUtils').createFakeConnector>,
}));
vi.mock('socket.io-client', () => ({
  io: (url: string, options: object) => fake.current?.connector(url, options),
}));

const refreshUser = vi.fn(() => Promise.resolve());
function withAuth(auth: Partial<AuthContextValue>, children: ReactNode) {
  return (
    <AuthContext value={{ ...loggedOutValue, refreshUser, ...auth }}>
      <SocketProvider>{children}</SocketProvider>
    </AuthContext>
  );
}
const loggedIn = { user: hiker };
const otherUser = { ...hiker, id: 6, email: 'ana@example.com' };

function notification(id: number, message: string): NotificationCreatedPayload {
  return {
    notification: {
      id,
      type: 'storm_alert',
      trail_id: 42,
      log_id: null,
      message,
      payload: {},
      is_read: false,
      read_at: null,
      created_at: '2026-12-10T12:30:00Z',
    },
    unread_count: 1,
    occurred_at: '2026-12-10T12:30:00Z',
  };
}

beforeEach(() => {
  fake.current = createFakeConnector();
  refreshUser.mockClear();
});
afterEach(() => {
  vi.useRealTimers();
});

const sockets = () => fake.current?.sockets ?? [];
const lastSocket = () => {
  const socket = sockets().at(-1);
  if (!socket) throw new Error('no socket');
  return socket;
};
const live = () => sockets().filter((socket) => socket.disconnectCalls === 0);

describe('connection lifecycle', () => {
  it('does not connect while logged out', () => {
    render(withAuth({}, <p>app</p>));
    expect(sockets()).toHaveLength(0);
    expect(screen.getByText('app')).toBeInTheDocument();
  });

  it('opens exactly one connection after login, also in StrictMode', () => {
    render(<StrictMode>{withAuth(loggedIn, <p>app</p>)}</StrictMode>);
    expect(live()).toHaveLength(1);
  });

  it('keeps one connection when the parent re-renders', () => {
    const { rerender } = render(withAuth(loggedIn, <p>one</p>));
    rerender(withAuth(loggedIn, <p>two</p>));
    expect(sockets()).toHaveLength(1);
  });

  it('closes the connection on logout', () => {
    const { rerender } = render(withAuth(loggedIn, <p>app</p>));
    rerender(withAuth({}, <p>app</p>));
    expect(lastSocket().disconnectCalls).toBe(1);
    expect(live()).toHaveLength(0);
  });

  it('closes the connection on unmount', () => {
    const { unmount } = render(withAuth(loggedIn, <p>app</p>));
    unmount();
    expect(live()).toHaveLength(0);
  });

  it('puts the token in the auth payload, never in the URL, and uses the newest one after a reconnect', () => {
    setToken('first');
    render(withAuth(loggedIn, <p>app</p>));
    const socket = lastSocket();
    expect(socket.options.auth).toBeTypeOf('function');
    expect(socket.url).not.toContain('first');
    expect(socket.authToken()).toBe('first');
    setToken('second');
    expect(socket.authToken()).toBe('second');
    expect(socket.options.transports).toEqual(['websocket']);
    expect(socket.url).toBe('http://api.test');
  });

  it('replaces the connection when the user changes and delivers nothing of the old one', async () => {
    const seen = vi.fn();
    function Listener() {
      useSocketEvent('storm.alert', seen);
      return null;
    }
    const { rerender } = render(withAuth(loggedIn, <Listener />));
    const first = lastSocket();
    rerender(withAuth({ user: otherUser }, <Listener />));
    expect(first.disconnectCalls).toBe(1);
    expect(live()).toHaveLength(1);
    act(() => first.serverSends('storm.alert', { trail_id: 1 }));
    expect(seen).not.toHaveBeenCalled();
    act(() => lastSocket().serverSends('storm.alert', { trail_id: 2 }));
    expect(seen).toHaveBeenCalledTimes(1);
  });

  it('does not show a toast of the previous account to the next one', () => {
    const { rerender } = render(withAuth(loggedIn, <p>app</p>));
    act(() => lastSocket().serverSends('notification.created', notification(1, 'Za Marka')));
    expect(screen.getByText('Za Marka')).toBeInTheDocument();
    rerender(withAuth({ user: otherUser }, <p>app</p>));
    expect(screen.queryByText('Za Marka')).not.toBeInTheDocument();
  });
});

describe('hooks without a provider or a user', () => {
  function Everything() {
    useSocketEvent('storm.alert', () => undefined);
    useTrailRoom(42);
    useOnSocketConnect(() => undefined);
    return <p>rendered</p>;
  }

  it('render and unmount safely without a SocketProvider', () => {
    const { unmount } = render(<Everything />);
    expect(screen.getByText('rendered')).toBeInTheDocument();
    unmount();
  });

  it('do nothing for a logged-out user', () => {
    render(withAuth({}, <Everything />));
    expect(sockets()).toHaveLength(0);
  });
});

describe('hooks with a connection', () => {
  it('useSocketEvent: a new handler each render does not add listeners; unmount removes it', () => {
    const calls: string[] = [];
    function Listener() {
      const [label, setLabel] = useState('a');
      useSocketEvent('storm.alert', () => calls.push(label));
      return <button onClick={() => setLabel('b')}>change</button>;
    }
    const view = render(withAuth(loggedIn, <Listener />));
    const socket = lastSocket();
    act(() => socket.serverSends('storm.alert', {}));
    act(() => screen.getByText('change').click());
    act(() => socket.serverSends('storm.alert', {}));
    expect(calls).toEqual(['a', 'b']); // once per event: one listener, newest handler
    view.unmount();
    act(() => socket.serverSends('storm.alert', {}));
    expect(calls).toHaveLength(2);
  });

  it('useTrailRoom: two components share one subscribe; unsubscribe after the last one', () => {
    function Room({ show }: { show: boolean }) {
      return show ? <Trail /> : null;
    }
    function Trail() {
      useTrailRoom(42);
      return null;
    }
    function Page({ second }: { second: boolean }) {
      return (
        <>
          <Trail />
          <Room show={second} />
        </>
      );
    }
    const { rerender } = render(withAuth(loggedIn, <Page second />));
    const socket = lastSocket();
    act(() => socket.serverAccepts());
    expect(socket.emittedEvents('trail.subscribe')).toHaveLength(1);
    rerender(withAuth(loggedIn, <Page second={false} />));
    expect(socket.emittedEvents('trail.unsubscribe')).toHaveLength(0);
    rerender(withAuth(loggedIn, <p>left the page</p>));
    expect(socket.emittedEvents('trail.unsubscribe')).toHaveLength(1);
  });

  it('useTrailRoom: subscribes again after a reconnect and ignores an invalid id', () => {
    function Trail({ id }: { id: number | null }) {
      useTrailRoom(id);
      return null;
    }
    render(
      withAuth(
        loggedIn,
        <>
          <Trail id={42} />
          <Trail id={null} />
          <Trail id={0} />
          <Trail id={1.5} />
        </>,
      ),
    );
    const socket = lastSocket();
    act(() => socket.serverAccepts());
    act(() => socket.serverDisconnects('transport close'));
    act(() => socket.serverAccepts());
    expect(socket.emittedEvents('trail.subscribe').map((entry) => entry.payload)).toEqual([
      { trail_id: 42 },
      { trail_id: 42 },
    ]);
  });

  it('useTrailRoom does not crash the page on a failed subscribe ack', () => {
    function Trail() {
      useTrailRoom(42);
      return <p>page</p>;
    }
    render(withAuth(loggedIn, <Trail />));
    const socket = lastSocket();
    act(() => socket.serverAccepts());
    act(() =>
      socket.emittedEvents('trail.subscribe')[0]?.ack?.({
        ok: false,
        error: { code: 'NOT_FOUND', message: 'x' },
      }),
    );
    expect(screen.getByText('page')).toBeInTheDocument();
  });

  it('useOnSocketConnect: runs after a reconnect with the newest callback', () => {
    const calls: string[] = [];
    function Reload({ label }: { label: string }) {
      useOnSocketConnect(() => calls.push(label));
      return null;
    }
    const { rerender } = render(withAuth(loggedIn, <Reload label="old" />));
    rerender(withAuth(loggedIn, <Reload label="new" />));
    act(() => lastSocket().serverAccepts());
    expect(calls).toEqual(['new']);
  });
});

describe('toasts', () => {
  beforeEach(() => vi.useFakeTimers({ shouldAdvanceTime: true }));

  it('shows exactly one toast per notification.created', () => {
    render(withAuth(loggedIn, <p>app</p>));
    act(() => lastSocket().serverSends('notification.created', notification(1, 'Nova oluja')));
    expect(screen.getAllByText('Nova oluja')).toHaveLength(1);
  });

  it('shows nothing for the other events', () => {
    render(withAuth(loggedIn, <p>app</p>));
    const socket = lastSocket();
    act(() => {
      socket.serverSends('storm.alert', {
        trail_id: 1,
        trail_name: 'Midžor',
        event_type: 'thunderstorm',
      });
      socket.serverSends('trail.log.created', { trail_id: 1, log: {}, is_new_record: true });
      socket.serverSends('role_request.created', { request_id: 1 });
      socket.serverSends('role_request.reviewed', { request_id: 1, status: 'approved' });
    });
    expect(document.querySelectorAll('.toast')).toHaveLength(0);
  });

  it('does not show the same notification twice', () => {
    render(withAuth(loggedIn, <p>app</p>));
    act(() => {
      lastSocket().serverSends('notification.created', notification(1, 'Jednom'));
      lastSocket().serverSends('notification.created', notification(1, 'Jednom'));
    });
    expect(screen.getAllByText('Jednom')).toHaveLength(1);
  });

  it('ignores a malformed notification', () => {
    render(withAuth(loggedIn, <p>app</p>));
    act(() => {
      lastSocket().serverSends('notification.created', { notification: { id: 'x', message: 1 } });
      lastSocket().serverSends('notification.created', null);
    });
    expect(document.querySelectorAll('.toast')).toHaveLength(0);
  });

  it('renders HTML in a message as text', () => {
    render(withAuth(loggedIn, <p>app</p>));
    const html = '<img src=x onerror="alert(1)"><b>podebljano</b>';
    act(() => lastSocket().serverSends('notification.created', notification(1, html)));
    expect(screen.getByText(html)).toBeInTheDocument();
    expect(document.querySelector('.toast img, .toast b')).toBeNull();
  });

  it('stacks toasts, keeps only the newest few, and exposes a live region', () => {
    render(withAuth(loggedIn, <p>app</p>));
    expect(screen.getByRole('status')).toHaveAttribute('aria-live', 'polite');
    act(() => {
      for (let id = 1; id <= MAX_VISIBLE_TOASTS + 2; id += 1) {
        lastSocket().serverSends('notification.created', notification(id, `Poruka ${id}`));
      }
    });
    expect(document.querySelectorAll('.toast')).toHaveLength(MAX_VISIBLE_TOASTS);
    expect(screen.queryByText('Poruka 1')).not.toBeInTheDocument();
    expect(screen.getByText(`Poruka ${MAX_VISIBLE_TOASTS + 2}`)).toBeInTheDocument();
  });

  it('can be closed by the user', async () => {
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    render(withAuth(loggedIn, <p>app</p>));
    act(() => lastSocket().serverSends('notification.created', notification(1, 'Zatvori me')));
    await user.click(screen.getByRole('button', { name: 'Zatvori obaveštenje' }));
    expect(screen.queryByText('Zatvori me')).not.toBeInTheDocument();
  });

  it('disappears by itself', () => {
    render(withAuth(loggedIn, <p>app</p>));
    act(() => lastSocket().serverSends('notification.created', notification(1, 'Nestajem')));
    act(() => {
      vi.advanceTimersByTime(TOAST_DURATION_MS + 1);
    });
    expect(screen.queryByText('Nestajem')).not.toBeInTheDocument();
  });

  it('leaves no timer behind on unmount', () => {
    const { unmount } = render(withAuth(loggedIn, <p>app</p>));
    act(() => lastSocket().serverSends('notification.created', notification(1, 'Tajmer')));
    unmount();
    expect(vi.getTimerCount()).toBe(0);
  });
});

describe('with the real AuthProvider', () => {
  function Probe() {
    const { user } = useAuth();
    return <p>{user ? `in:${user.email}` : 'out'}</p>;
  }
  const originalAdapter = apiClient.defaults.adapter;

  function answerMeWith(status: number | 'ok') {
    const adapter: AxiosAdapter = (config) => {
      if (status === 'ok') {
        return Promise.resolve({
          status: 200,
          statusText: 'OK',
          data: { data: { user: hiker } },
          headers: {},
          config,
        });
      }
      const response = { status, statusText: '', data: {}, headers: new AxiosHeaders(), config };
      return Promise.reject(new AxiosError('failed', undefined, config, null, response));
    };
    apiClient.defaults.adapter = adapter;
  }

  beforeEach(() => {
    setToken('valid-token');
    answerMeWith('ok');
  });
  afterEach(() => {
    apiClient.defaults.adapter = originalAdapter;
    clearToken();
  });

  async function mountLoggedIn() {
    render(
      <StrictMode>
        <AuthProvider>
          <SocketProvider>
            <Probe />
          </SocketProvider>
        </AuthProvider>
      </StrictMode>,
    );
    await screen.findByText(`in:${hiker.email}`);
    await act(async () => undefined);
  }

  it('connects once, and a rejected socket handshake with a bad token (REST 401) ends the session', async () => {
    await mountLoggedIn();
    expect(live()).toHaveLength(1);
    answerMeWith(401);
    act(() => lastSocket().serverRefuses());
    expect(await screen.findByText('out')).toBeInTheDocument();
    expect(getToken()).toBeNull();
    expect(live()).toHaveLength(0);
  });

  it('a rejected handshake while the server is down (REST 503) keeps the user logged in and tries again', async () => {
    await mountLoggedIn();
    answerMeWith(503);
    const socket = lastSocket();
    act(() => socket.serverRefuses());
    await act(async () => undefined);
    expect(screen.getByText(`in:${hiker.email}`)).toBeInTheDocument();
    expect(getToken()).toBe('valid-token');
    await vi.waitFor(() => expect(socket.connectCalls).toBe(1), {
      timeout: RECONNECT_BASE_DELAY_MS + 1_000,
    });
  });

  it('after "io server disconnect" a deleted account (REST 401) is logged out', async () => {
    await mountLoggedIn();
    answerMeWith(401);
    act(() => lastSocket().serverDisconnects('io server disconnect'));
    expect(await screen.findByText('out')).toBeInTheDocument();
    expect(live()).toHaveLength(0);
  });
});
