import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import {
  MAX_SUBSCRIBE_RETRIES,
  RECONNECT_BASE_DELAY_MS,
  RECONNECT_MAX_DELAY_MS,
  SUBSCRIBE_RETRY_DELAY_MS,
  SocketClient,
} from './SocketClient';
import { createFakeConnector } from './testUtils';

function setup(overrides: { verifySession?: () => Promise<void>; token?: string | null } = {}) {
  const fake = createFakeConnector();
  let token: string | null = overrides.token === undefined ? 'token-1' : overrides.token;
  const verifySession = overrides.verifySession ?? vi.fn(() => Promise.resolve());
  const client = new SocketClient({
    url: 'http://socket.test',
    getToken: () => token,
    verifySession,
    connector: fake.connector,
  });
  return {
    fake,
    client,
    verifySession,
    setToken: (value: string | null) => {
      token = value;
    },
  };
}

beforeEach(() => vi.useFakeTimers());
afterEach(() => vi.useRealTimers());

describe('connection', () => {
  it('connects with websocket only and a token function, never a token in the URL', () => {
    const { client, fake } = setup();
    client.open();
    expect(fake.last.url).toBe('http://socket.test');
    expect(fake.last.options.transports).toEqual(['websocket']);
    expect(typeof fake.last.options.auth).toBe('function');
    expect(fake.last.authToken()).toBe('token-1');
    expect(fake.last.url).not.toContain('token');
  });

  it('reads the newest token on every connect', () => {
    const { client, fake, setToken } = setup();
    client.open();
    setToken('token-2');
    expect(fake.last.authToken()).toBe('token-2');
  });

  it('open twice makes one socket; close then open makes a new one', () => {
    const { client, fake } = setup();
    client.open();
    client.open();
    expect(fake.sockets).toHaveLength(1);
    client.close();
    expect(fake.sockets[0]?.disconnectCalls).toBe(1);
    client.open();
    expect(fake.sockets).toHaveLength(2);
  });

  it('delivers nothing after close', () => {
    const { client, fake } = setup();
    const handler = vi.fn();
    client.on('storm.alert', handler);
    client.open();
    const socket = fake.last;
    client.close();
    socket.serverSends('storm.alert', { trail_id: 1 });
    expect(handler).not.toHaveBeenCalled();
  });
});

describe('events', () => {
  it('delivers an event to every handler and stops after unsubscribe', () => {
    const { client, fake } = setup();
    const first = vi.fn();
    const second = vi.fn();
    client.on('storm.alert', first);
    const off = client.on('storm.alert', second);
    client.open();
    fake.last.serverSends('storm.alert', { trail_id: 1 });
    off();
    fake.last.serverSends('storm.alert', { trail_id: 2 });
    expect(first).toHaveBeenCalledTimes(2);
    expect(second).toHaveBeenCalledTimes(1);
  });

  it('handlers registered before open keep working', () => {
    const { client, fake } = setup();
    const handler = vi.fn();
    client.on('trail.log.created', handler);
    client.open();
    fake.last.serverSends('trail.log.created', { trail_id: 7 });
    expect(handler).toHaveBeenCalledWith({ trail_id: 7 });
  });

  it('calls connect listeners on every connect, not when registering', () => {
    const { client, fake } = setup();
    client.open();
    fake.last.serverAccepts();
    const listener = vi.fn();
    client.onConnect(listener);
    expect(listener).not.toHaveBeenCalled();
    fake.last.serverDisconnects('transport close');
    fake.last.serverAccepts();
    expect(listener).toHaveBeenCalledTimes(1);
  });
});

describe('trail rooms', () => {
  it('two users of one trail send one subscribe, and unsubscribe only after the last leaves', () => {
    const { client, fake } = setup();
    client.open();
    fake.last.serverAccepts();
    const leaveFirst = client.joinTrail(42);
    const leaveSecond = client.joinTrail(42);
    expect(fake.last.emittedEvents('trail.subscribe')).toHaveLength(1);
    expect(fake.last.emittedEvents('trail.subscribe')[0]?.payload).toEqual({ trail_id: 42 });
    leaveFirst();
    leaveFirst(); // a double cleanup must not count twice
    expect(fake.last.emittedEvents('trail.unsubscribe')).toHaveLength(0);
    leaveSecond();
    expect(fake.last.emittedEvents('trail.unsubscribe')).toHaveLength(1);
    expect(fake.last.emittedEvents('trail.unsubscribe')[0]?.payload).toEqual({ trail_id: 42 });
  });

  it('subscribes when the socket connects later and again after every reconnect', () => {
    const { client, fake } = setup();
    client.open();
    client.joinTrail(42);
    expect(fake.last.emittedEvents('trail.subscribe')).toHaveLength(0);
    fake.last.serverAccepts();
    expect(fake.last.emittedEvents('trail.subscribe')).toHaveLength(1);
    fake.last.serverDisconnects('transport close');
    fake.last.serverAccepts();
    expect(fake.last.emittedEvents('trail.subscribe')).toHaveLength(2);
  });

  it('does not resubscribe a trail everyone has left', () => {
    const { client, fake } = setup();
    client.open();
    fake.last.serverAccepts();
    client.joinTrail(42)();
    fake.last.serverDisconnects('transport close');
    fake.last.serverAccepts();
    expect(fake.last.emittedEvents('trail.subscribe')).toHaveLength(1);
  });

  it('survives NOT_FOUND and VALIDATION_ERROR acks without retrying', () => {
    const { client, fake, verifySession } = setup();
    client.open();
    fake.last.serverAccepts();
    client.joinTrail(42);
    fake.last.emittedEvents('trail.subscribe')[0]?.ack?.({
      ok: false,
      error: { code: 'NOT_FOUND', message: 'x' },
    });
    fake.last.emittedEvents('trail.subscribe')[0]?.ack?.({
      ok: false,
      error: { code: 'VALIDATION_ERROR', message: 'x' },
    });
    vi.advanceTimersByTime(60_000);
    expect(fake.last.emittedEvents('trail.subscribe')).toHaveLength(1);
    expect(verifySession).not.toHaveBeenCalled();
  });

  it('retries SERVICE_UNAVAILABLE a limited number of times', () => {
    const { client, fake } = setup();
    client.open();
    fake.last.serverAccepts();
    client.joinTrail(42);
    const unavailable = { ok: false, error: { code: 'SERVICE_UNAVAILABLE', message: 'x' } };
    for (let attempt = 1; attempt <= MAX_SUBSCRIBE_RETRIES + 2; attempt += 1) {
      fake.last.emittedEvents('trail.subscribe').at(-1)?.ack?.(unavailable);
      vi.advanceTimersByTime(SUBSCRIBE_RETRY_DELAY_MS * attempt);
    }
    expect(fake.last.emittedEvents('trail.subscribe')).toHaveLength(1 + MAX_SUBSCRIBE_RETRIES);
  });

  it('cancels a pending retry when the last user leaves', () => {
    const { client, fake } = setup();
    client.open();
    fake.last.serverAccepts();
    const leave = client.joinTrail(42);
    fake.last.emittedEvents('trail.subscribe')[0]?.ack?.({
      ok: false,
      error: { code: 'SERVICE_UNAVAILABLE', message: 'x' },
    });
    leave();
    vi.advanceTimersByTime(60_000);
    expect(fake.last.emittedEvents('trail.subscribe')).toHaveLength(1);
  });

  it('checks the session when a subscribe is answered UNAUTHORIZED', () => {
    const { client, fake, verifySession } = setup();
    client.open();
    fake.last.serverAccepts();
    client.joinTrail(42);
    fake.last.emittedEvents('trail.subscribe')[0]?.ack?.({
      ok: false,
      error: { code: 'UNAUTHORIZED', message: 'x' },
    });
    expect(verifySession).toHaveBeenCalledTimes(1);
  });

  it('ignores the ack of a socket that was closed', () => {
    const { client, fake, verifySession } = setup();
    client.open();
    fake.last.serverAccepts();
    client.joinTrail(42);
    const ack = fake.last.emittedEvents('trail.subscribe')[0]?.ack;
    client.close();
    ack?.({ ok: false, error: { code: 'UNAUTHORIZED', message: 'x' } });
    expect(verifySession).not.toHaveBeenCalled();
  });
});

describe('refused handshake and server-side disconnect', () => {
  it('UNAUTHORIZED: verifies the session, and when it is still valid reconnects later', async () => {
    const { client, fake, verifySession } = setup();
    client.open();
    fake.last.serverRefuses();
    expect(verifySession).toHaveBeenCalledTimes(1);
    await vi.advanceTimersByTimeAsync(0);
    expect(fake.last.connectCalls).toBe(0);
    await vi.advanceTimersByTimeAsync(RECONNECT_BASE_DELAY_MS);
    expect(fake.last.connectCalls).toBe(1);
  });

  it('UNAUTHORIZED with a failing check (server down): still reconnects, with growing delays up to a maximum', async () => {
    const verifySession = vi.fn(() => Promise.reject(new Error('503')));
    const { client, fake } = setup({ verifySession });
    client.open();
    let expected = RECONNECT_BASE_DELAY_MS;
    for (let attempt = 0; attempt < 8; attempt += 1) {
      fake.last.serverRefuses();
      await vi.advanceTimersByTimeAsync(0);
      await vi.advanceTimersByTimeAsync(expected - 1);
      expect(fake.last.connectCalls).toBe(attempt);
      await vi.advanceTimersByTimeAsync(1);
      expect(fake.last.connectCalls).toBe(attempt + 1);
      expected = Math.min(expected * 2, RECONNECT_MAX_DELAY_MS);
    }
    expect(expected).toBe(RECONNECT_MAX_DELAY_MS);
  });

  it('UNAUTHORIZED when the session ended (no token left): does not reconnect', async () => {
    const { client, fake, setToken } = setup({
      verifySession: () => Promise.reject(new Error('401')),
    });
    client.open();
    setToken(null); // what the API client does on a 401
    fake.last.serverRefuses();
    await vi.advanceTimersByTimeAsync(RECONNECT_MAX_DELAY_MS * 2);
    expect(fake.last.connectCalls).toBe(0);
  });

  it('does not start a second check while one is running', () => {
    const verifySession = vi.fn(() => new Promise<void>(() => undefined));
    const { client, fake } = setup({ verifySession });
    client.open();
    fake.last.serverRefuses();
    fake.last.serverRefuses();
    expect(verifySession).toHaveBeenCalledTimes(1);
  });

  it('other connect errors are left to Socket.IO', async () => {
    const { client, fake, verifySession } = setup();
    client.open();
    fake.last.serverUnreachable();
    await vi.advanceTimersByTimeAsync(RECONNECT_MAX_DELAY_MS * 2);
    expect(verifySession).not.toHaveBeenCalled();
    expect(fake.last.connectCalls).toBe(0);
  });

  it('"io server disconnect" verifies the session and reconnects when it is still valid', async () => {
    const { client, fake, verifySession } = setup();
    client.open();
    fake.last.serverAccepts();
    fake.last.serverDisconnects('io server disconnect');
    expect(verifySession).toHaveBeenCalledTimes(1);
    await vi.advanceTimersByTimeAsync(RECONNECT_BASE_DELAY_MS);
    expect(fake.last.connectCalls).toBe(1);
  });

  it('other disconnect reasons are left to Socket.IO', async () => {
    const { client, fake, verifySession } = setup();
    client.open();
    fake.last.serverAccepts();
    fake.last.serverDisconnects('transport close');
    await vi.advanceTimersByTimeAsync(RECONNECT_MAX_DELAY_MS * 2);
    expect(verifySession).not.toHaveBeenCalled();
    expect(fake.last.connectCalls).toBe(0);
  });

  it('close cancels a scheduled reconnect', async () => {
    const { client, fake } = setup();
    client.open();
    const socket = fake.last;
    socket.serverRefuses();
    await vi.advanceTimersByTimeAsync(0);
    client.close();
    await vi.advanceTimersByTimeAsync(RECONNECT_MAX_DELAY_MS * 2);
    expect(socket.connectCalls).toBe(0);
  });
});

describe('robustness', () => {
  it('a throwing event handler does not stop the others', () => {
    const { client, fake } = setup();
    const second = vi.fn();
    client.on('storm.alert', () => {
      throw new Error('boom');
    });
    client.on('storm.alert', second);
    client.open();
    expect(() => fake.last.serverSends('storm.alert', {})).not.toThrow();
    expect(second).toHaveBeenCalledTimes(1);
  });

  it('a throwing connect listener does not stop the others', () => {
    const { client, fake } = setup();
    const second = vi.fn();
    client.onConnect(() => {
      throw new Error('boom');
    });
    client.onConnect(second);
    client.open();
    expect(() => fake.last.serverAccepts()).not.toThrow();
    expect(second).toHaveBeenCalledTimes(1);
  });

  it('close during a pending session check, then open: a refused handshake is still handled', async () => {
    let finish: () => void = () => undefined;
    const verifySession = vi
      .fn<() => Promise<void>>()
      .mockImplementationOnce(() => new Promise<void>((resolve) => (finish = resolve)))
      .mockResolvedValue(undefined);
    const { client, fake } = setup({ verifySession });
    client.open();
    fake.last.serverRefuses();
    client.close();
    client.open();
    fake.last.serverRefuses();
    expect(verifySession).toHaveBeenCalledTimes(2);
    finish();
    await vi.advanceTimersByTimeAsync(RECONNECT_BASE_DELAY_MS);
    expect(fake.last.connectCalls).toBe(1);
  });

  it('ignores the ack of a room that was left and joined again', () => {
    const { client, fake } = setup();
    client.open();
    fake.last.serverAccepts();
    client.joinTrail(5)();
    client.joinTrail(5);
    const [stale, current] = fake.last.emittedEvents('trail.subscribe');
    stale?.ack?.({ ok: false, error: { code: 'SERVICE_UNAVAILABLE', message: 'x' } });
    vi.advanceTimersByTime(60_000);
    expect(fake.last.emittedEvents('trail.subscribe')).toHaveLength(2);
    current?.ack?.({ ok: false, error: { code: 'SERVICE_UNAVAILABLE', message: 'x' } });
    vi.advanceTimersByTime(SUBSCRIBE_RETRY_DELAY_MS);
    expect(fake.last.emittedEvents('trail.subscribe')).toHaveLength(3);
  });
});
