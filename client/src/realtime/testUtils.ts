import type { ManagerOptions, Socket, SocketOptions } from 'socket.io-client';

type Listener = (...args: never[]) => void;
type Ack = (response: unknown) => void;

export interface Emitted {
  event: string;
  payload: unknown;
  ack?: Ack;
}

/** Stand-in for a Socket.IO client socket, with helpers that play the server. */
export class FakeSocket {
  connected = false;
  /** Like Socket.IO: false after a refused handshake or a server-side disconnect (no automatic retry). */
  active = true;
  disconnectCalls = 0;
  connectCalls = 0;
  readonly emitted: Emitted[] = [];
  private readonly listeners = new Map<string, Set<Listener>>();
  private anyListeners = new Set<(event: string, payload: unknown) => void>();

  constructor(
    readonly url: string,
    readonly options: Partial<ManagerOptions & SocketOptions>,
  ) {}

  on(event: string, listener: Listener): this {
    const set = this.listeners.get(event) ?? new Set();
    set.add(listener);
    this.listeners.set(event, set);
    return this;
  }
  onAny(listener: (event: string, payload: unknown) => void): this {
    this.anyListeners.add(listener);
    return this;
  }
  offAny(): this {
    this.anyListeners = new Set();
    return this;
  }
  removeAllListeners(): this {
    this.listeners.clear();
    return this;
  }
  emit(event: string, payload?: unknown, ack?: Ack): this {
    this.emitted.push({ event, payload, ack });
    return this;
  }
  connect(): this {
    this.connectCalls += 1;
    this.active = true;
    return this;
  }
  disconnect(): this {
    this.disconnectCalls += 1;
    this.connected = false;
    return this;
  }

  /** The token the client would send now (`auth` is a function). */
  authToken(): unknown {
    let sent: unknown;
    (this.options.auth as (send: (data: object) => void) => void)((data) => {
      sent = (data as { token?: unknown }).token;
    });
    return sent;
  }
  emittedEvents(name: string): Emitted[] {
    return this.emitted.filter((entry) => entry.event === name);
  }

  serverAccepts(): void {
    this.connected = true;
    this.fire('connect');
  }
  serverRefuses(code = 'UNAUTHORIZED'): void {
    this.connected = false;
    this.active = false;
    this.fire(
      'connect_error',
      Object.assign(new Error('refused'), { data: { code, message: 'x' } }),
    );
  }
  serverUnreachable(): void {
    this.fire('connect_error', new Error('xhr poll error'));
  }
  serverDisconnects(reason: string): void {
    this.connected = false;
    this.active = reason !== 'io server disconnect' && reason !== 'io client disconnect';
    this.fire('disconnect', reason);
  }
  serverSends(event: string, payload: unknown): void {
    [...this.anyListeners].forEach((listener) => listener(event, payload));
    this.fire(event, payload);
  }

  private fire(event: string, ...args: unknown[]): void {
    [...(this.listeners.get(event) ?? [])].forEach((listener) =>
      (listener as (...a: unknown[]) => void)(...args),
    );
  }
}

/** A connector that records every socket it creates. */
export function createFakeConnector() {
  const sockets: FakeSocket[] = [];
  const connector = (url: string, options: Partial<ManagerOptions & SocketOptions>): Socket => {
    const socket = new FakeSocket(url, options);
    sockets.push(socket);
    return socket as unknown as Socket;
  };
  return {
    sockets,
    connector,
    get last(): FakeSocket {
      const socket = sockets.at(-1);
      if (!socket) throw new Error('No socket was created.');
      return socket;
    },
  };
}
