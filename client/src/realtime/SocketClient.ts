import { io, type ManagerOptions, type Socket, type SocketOptions } from 'socket.io-client';
import {
  TRAIL_SUBSCRIBE,
  TRAIL_UNSUBSCRIBE,
  UNAUTHORIZED_CODE,
  type ServerEventMap,
  type ServerEventName,
  type TrailRoomAck,
  type TrailRoomPayload,
} from './events';

/** First wait before a refused or server-closed connection is tried again; doubles up to the maximum. */
export const RECONNECT_BASE_DELAY_MS = 1_000;
export const RECONNECT_MAX_DELAY_MS = 30_000;
/** `trail.subscribe` answered SERVICE_UNAVAILABLE: wait, then try again, at most this many times. */
export const SUBSCRIBE_RETRY_DELAY_MS = 2_000;
export const MAX_SUBSCRIBE_RETRIES = 3;

type Handler = (payload: never) => void;
type Connector = (url: string, options: Partial<ManagerOptions & SocketOptions>) => Socket;

export interface SocketClientOptions {
  url: string;
  /** Read on every (re)connect, so a reconnect never uses an old token. */
  getToken: () => string | null;
  /**
   * Asks the auth layer whether the session is still valid (`refreshUser`). Resolves when it is. A rejected token ends
   * the session inside the API client; any other failure (server down) rejects and leaves the user logged in.
   */
  verifySession: () => Promise<void>;
  /** Replaceable in tests. */
  connector?: Connector;
}

interface RoomState {
  users: number;
  retries: number;
  retryTimer: ReturnType<typeof setTimeout> | null;
}

/**
 * One Socket.IO connection of one logged-in user. Created for a user, opened and closed by the provider and never
 * shared between users. Hooks register handlers here, so they work before the socket exists and across reconnects.
 */
export class SocketClient {
  private socket: Socket | null = null;
  private readonly handlers = new Map<string, Set<Handler>>();
  private readonly connectListeners = new Set<() => void>();
  private readonly rooms = new Map<number, RoomState>();
  private reconnectTimer: ReturnType<typeof setTimeout> | null = null;
  private reconnectAttempts = 0;
  private verifying = false;

  constructor(private readonly options: SocketClientOptions) {}

  get isOpen(): boolean {
    return this.socket !== null;
  }

  /** Opens the connection. Safe to call twice (React StrictMode runs effects twice). */
  open(): void {
    if (this.socket) return;
    const connector = this.options.connector ?? io;
    const socket = connector(this.options.url, {
      transports: ['websocket'],
      // A function, so the token is read at every connect and never ends up in the URL.
      auth: (send) => send({ token: this.options.getToken() }),
    });
    this.socket = socket;
    socket.onAny((event: string, payload: unknown) => this.dispatch(socket, event, payload));
    socket.on('connect', () => this.handleConnect(socket));
    socket.on('connect_error', (error: Error & { data?: { code?: string } }) =>
      this.handleConnectError(socket, error),
    );
    socket.on('disconnect', (reason: Socket.DisconnectReason) =>
      this.handleDisconnect(socket, reason),
    );
  }

  /** Closes the connection for good; nothing is delivered afterwards. Handlers and room users are kept for a reopen. */
  close(): void {
    const socket = this.socket;
    if (!socket) return;
    this.socket = null;
    this.clearReconnectTimer();
    this.reconnectAttempts = 0;
    this.verifying = false;
    this.rooms.forEach((room) => this.clearRetryTimer(room));
    socket.removeAllListeners();
    socket.offAny();
    socket.disconnect();
  }

  on<E extends ServerEventName>(
    event: E,
    handler: (payload: ServerEventMap[E]) => void,
  ): () => void {
    const set = this.handlers.get(event) ?? new Set<Handler>();
    const stored = handler as Handler;
    set.add(stored);
    this.handlers.set(event, set);
    return () => {
      set.delete(stored);
    };
  }

  /** `listener` runs on every connect after registration, the first one included. Not called when already connected. */
  onConnect(listener: () => void): () => void {
    this.connectListeners.add(listener);
    return () => {
      this.connectListeners.delete(listener);
    };
  }

  /** Counts users per trail: `trail.subscribe` for the first, `trail.unsubscribe` after the last has left. */
  joinTrail(trailId: number): () => void {
    const room = this.rooms.get(trailId) ?? { users: 0, retries: 0, retryTimer: null };
    room.users += 1;
    this.rooms.set(trailId, room);
    if (room.users === 1) this.subscribe(trailId);
    let left = false;
    return () => {
      if (left) return;
      left = true;
      this.leaveTrail(trailId);
    };
  }

  private leaveTrail(trailId: number): void {
    const room = this.rooms.get(trailId);
    if (!room) return;
    room.users -= 1;
    if (room.users > 0) return;
    this.clearRetryTimer(room);
    this.rooms.delete(trailId);
    if (this.socket?.connected) {
      this.socket.emit(TRAIL_UNSUBSCRIBE, { trail_id: trailId } satisfies TrailRoomPayload);
    }
  }

  private subscribe(trailId: number): void {
    const socket = this.socket;
    const room = this.rooms.get(trailId);
    if (!socket?.connected || !room) return; // handleConnect subscribes every wanted room
    socket.emit(
      TRAIL_SUBSCRIBE,
      { trail_id: trailId } satisfies TrailRoomPayload,
      (ack: TrailRoomAck) => {
        // An answer for a room that was left and joined again belongs to the old room.
        if (this.socket === socket && this.rooms.get(trailId) === room)
          this.handleSubscribeAck(trailId, room, ack);
      },
    );
  }

  private handleSubscribeAck(trailId: number, room: RoomState, ack: TrailRoomAck): void {
    if (ack.ok) return;
    switch (ack.error.code) {
      case 'SERVICE_UNAVAILABLE':
        this.retrySubscribe(trailId, room);
        break;
      case 'UNAUTHORIZED':
        this.checkSession();
        break;
      default:
        // NOT_FOUND, VALIDATION_ERROR: retrying cannot help. The page keeps working without live updates.
        break;
    }
  }

  private retrySubscribe(trailId: number, room: RoomState): void {
    if (room.retries >= MAX_SUBSCRIBE_RETRIES || room.retryTimer) return;
    room.retries += 1;
    room.retryTimer = setTimeout(() => {
      room.retryTimer = null;
      if (this.rooms.get(trailId) === room) this.subscribe(trailId);
    }, SUBSCRIBE_RETRY_DELAY_MS * room.retries);
  }

  private clearRetryTimer(room: RoomState): void {
    if (room.retryTimer) clearTimeout(room.retryTimer);
    room.retryTimer = null;
  }

  private dispatch(socket: Socket, event: string, payload: unknown): void {
    if (this.socket !== socket) return; // a closed client delivers nothing
    [...(this.handlers.get(event) ?? [])].forEach((handler) =>
      this.runIsolated(() => (handler as (value: unknown) => void)(payload)),
    );
  }

  private handleConnect(socket: Socket): void {
    if (this.socket !== socket) return;
    this.reconnectAttempts = 0;
    this.clearReconnectTimer();
    // The server forgot every room with the old connection.
    this.rooms.forEach((room, trailId) => {
      this.clearRetryTimer(room);
      room.retries = 0;
      this.subscribe(trailId);
    });
    // Events that arrived while offline are lost, so the modules reload what is on screen.
    [...this.connectListeners].forEach((listener) => this.runIsolated(listener));
  }

  /** One failing module must not stop the others. Nothing is logged: a payload may hold personal data. */
  private runIsolated(callback: () => void): void {
    try {
      callback();
    } catch {
      // The failing handler belongs to another module; the connection and its other handlers keep working.
    }
  }

  private handleConnectError(socket: Socket, error: Error & { data?: { code?: string } }): void {
    if (this.socket !== socket) return;
    // UNAUTHORIZED also means "Redis or the database is down" (§3), so it does not end the session by itself.
    if (error.data?.code === UNAUTHORIZED_CODE) this.checkSession();
    // Other errors (server unreachable): Socket.IO retries by itself with its own backoff.
  }

  private handleDisconnect(socket: Socket, reason: Socket.DisconnectReason): void {
    if (this.socket !== socket) return;
    this.rooms.forEach((room) => this.clearRetryTimer(room));
    // Socket.IO does not reconnect after "io server disconnect" (disconnect_user, server shutdown).
    if (reason === 'io server disconnect') this.checkSession();
  }

  /** Real token problem -> the API client ends the session and the provider closes this client. Otherwise try later. */
  private checkSession(): void {
    if (this.verifying) return;
    const socket = this.socket;
    if (!socket) return;
    this.verifying = true;
    this.options
      .verifySession()
      .catch(() => undefined)
      .finally(() => {
        if (this.socket !== socket) return; // closed meanwhile; close() already reset the flag
        this.verifying = false;
        // Without a token the session just ended (401), and the provider is about to close this client.
        if (this.options.getToken() !== null) this.scheduleReconnect(socket);
      });
  }

  private scheduleReconnect(socket: Socket): void {
    if (this.reconnectTimer || socket.active || socket.connected) return;
    const delay = Math.min(
      RECONNECT_BASE_DELAY_MS * 2 ** this.reconnectAttempts,
      RECONNECT_MAX_DELAY_MS,
    );
    this.reconnectAttempts += 1;
    this.reconnectTimer = setTimeout(() => {
      this.reconnectTimer = null;
      if (this.socket === socket) socket.connect();
    }, delay);
  }

  private clearReconnectTimer(): void {
    if (this.reconnectTimer) clearTimeout(this.reconnectTimer);
    this.reconnectTimer = null;
  }
}
