import { useSyncExternalStore } from 'react';
import { useAuth } from '../auth/useAuth';
import { fetchUnreadCount } from './notificationsApi';

/**
 * The one source of truth for the unread count. The bell sits in the layout and the page in the router outlet, and
 * they share no parent that this module owns, so the count lives in a module-level store read with
 * `useSyncExternalStore` (no new library, no change to `app/providers.tsx`).
 *
 * The count is always a value from the server (list meta, counter endpoint, PATCH answer or event), never +1/-1.
 * Answers can arrive out of order, so every write is stamped with a logical clock:
 * - a request takes a ticket when it is sent; its answer is applied only if no newer write happened since;
 * - an event applies at once and counts as the newest write;
 * - a new owner (login, logout, other account) starts a new epoch, which drops every answer still on its way.
 */

/** A page that just loaded already holds a fresh count: reloading right after a socket connect would be a duplicate. */
export const RECENT_REQUEST_MS = 2_000;

export interface Ticket {
  readonly epoch: number;
  readonly seq: number;
}

let state: { owner: number | null; unread: number | null } = { owner: null, unread: null };
let epoch = 0;
let clock = 0;
let lastWrite = 0;
let lastRequestAt = 0;
let inFlight: { epoch: number; promise: Promise<void> } | null = null;
const listeners = new Set<() => void>();

function emit(): void {
  listeners.forEach((listener) => listener());
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

/** `null` while unknown (not loaded yet, or the last load failed): never shown as a zero. */
export function useUnreadCount(): number | null {
  const { user } = useAuth();
  const snapshot = useSyncExternalStore(subscribe, () => state);
  // Until the owner is bound (the first render after a user change) the old owner's number must not show.
  return snapshot.owner !== null && snapshot.owner === (user?.id ?? null) ? snapshot.unread : null;
}

export function getUnreadCount(): number | null {
  return state.unread;
}

/** Called with the logged-in user's id (or null). A different owner empties the store. */
export function bindOwner(userId: number | null): void {
  if (state.owner === userId) return;
  state = { owner: userId, unread: null };
  epoch += 1;
  lastWrite = 0;
  inFlight = null;
  emit();
}

/** Test helper: forgets everything, including the owner. */
export function resetUnreadStore(): void {
  state = { owner: null, unread: null };
  epoch += 1;
  clock = 0;
  lastWrite = 0;
  lastRequestAt = 0;
  inFlight = null;
  emit();
}

export function beginRequest(): Ticket {
  clock += 1;
  return { epoch, seq: clock };
}

/** True when the counter itself was loaded a moment ago (marking as read does not count). */
export function wasRequestedRecently(): boolean {
  return Date.now() - lastRequestAt < RECENT_REQUEST_MS;
}

export function isCurrent(ticket: Ticket): boolean {
  return ticket.epoch === epoch;
}

function isCount(value: unknown): value is number {
  return typeof value === 'number' && Number.isInteger(value) && value >= 0;
}

/** Applies a server count. Without a ticket (an event) it is the newest write. Returns false when dropped. */
export function applyCount(count: unknown, ticket?: Ticket): boolean {
  if (!isCount(count)) return false;
  if (ticket) {
    if (ticket.epoch !== epoch || ticket.seq < lastWrite) return false;
    lastWrite = ticket.seq;
  } else {
    clock += 1;
    lastWrite = clock;
  }
  if (state.unread !== count) {
    state = { ...state, unread: count };
    emit();
  }
  return true;
}

/** Loads the counter. Calls made while a load is running share it (React StrictMode, bell plus page). */
export function loadUnreadCount(): Promise<void> {
  if (inFlight && inFlight.epoch === epoch) return inFlight.promise;
  lastRequestAt = Date.now();
  const ticket = beginRequest();
  const promise = fetchUnreadCount()
    .then((count) => {
      applyCount(count, ticket);
    })
    .catch(() => {
      // The count stays as it was (unknown or the last known value); the next event, connect or visit tries again.
    })
    .finally(() => {
      if (inFlight?.promise === promise) inFlight = null;
    });
  inFlight = { epoch: ticket.epoch, promise };
  return promise;
}
