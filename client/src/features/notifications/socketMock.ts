import { useEffect, useRef } from 'react';
import { act } from '@testing-library/react';

type Handler = (payload: unknown) => void;
const eventHandlers = new Map<string, Set<Handler>>();
const connectHandlers = new Set<() => void>();

/** Drop-in replacement for `../../realtime` hooks that tests can drive by hand. */
export const realtimeMock = {
  useSocketEvent(event: string, handler: Handler) {
    const latest = useRef(handler);
    useEffect(() => {
      latest.current = handler;
    });
    useEffect(() => {
      const wrapper: Handler = (payload) => latest.current(payload);
      const set = eventHandlers.get(event) ?? new Set<Handler>();
      set.add(wrapper);
      eventHandlers.set(event, set);
      return () => {
        set.delete(wrapper);
      };
    }, [event]);
  },
  useOnSocketConnect(callback: () => void) {
    const latest = useRef(callback);
    useEffect(() => {
      latest.current = callback;
    });
    useEffect(() => {
      const wrapper = () => latest.current();
      connectHandlers.add(wrapper);
      return () => {
        connectHandlers.delete(wrapper);
      };
    }, []);
  },
  useTrailRoom() {},
};

export function emitSocketEvent(event: string, payload: unknown): void {
  act(() => {
    [...(eventHandlers.get(event) ?? [])].forEach((handler) => handler(payload));
  });
}

export function emitSocketConnect(): void {
  act(() => {
    [...connectHandlers].forEach((handler) => handler());
  });
}

export function listenerCount(): number {
  return (eventHandlers.get('notification.created')?.size ?? 0) + connectHandlers.size;
}
