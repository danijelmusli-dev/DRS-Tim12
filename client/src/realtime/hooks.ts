import { useContext, useEffect, useRef } from 'react';
import type { ServerEventMap, ServerEventName } from './events';
import { SocketContext } from './SocketContext';

/** Keeps the newest callback without making the caller's effect depend on it. */
function useLatest<T>(value: T) {
  const ref = useRef(value);
  useEffect(() => {
    ref.current = value;
  });
  return ref;
}

/**
 * Listens for one server event. The handler may change on every render; the listener is added once and removed on
 * unmount. Does nothing while logged out or outside a `SocketProvider`. Events are at most once: never rely on them alone.
 */
export function useSocketEvent<E extends ServerEventName>(
  event: E,
  handler: (payload: ServerEventMap[E]) => void,
): void {
  const client = useContext(SocketContext);
  const latest = useLatest(handler);
  useEffect(() => client?.on(event, (payload) => latest.current(payload)), [client, event, latest]);
}

/**
 * Joins the live room of a trail (`trail.subscribe`) while the component is mounted. Several components may use the
 * same trail: the room is left when the last one unmounts. The room is joined again after every reconnect.
 */
export function useTrailRoom(trailId: number | null | undefined): void {
  const client = useContext(SocketContext);
  useEffect(() => {
    if (!client || typeof trailId !== 'number' || !Number.isInteger(trailId) || trailId <= 0)
      return;
    return client.joinTrail(trailId);
  }, [client, trailId]);
}

/**
 * Calls `callback` every time the connection is (re)established after the component mounted. Events sent while offline
 * are lost, so use it to reload data that is on screen. Not called when the socket is already connected at mount.
 */
export function useOnSocketConnect(callback: () => void): void {
  const client = useContext(SocketContext);
  const latest = useLatest(callback);
  useEffect(() => client?.onConnect(() => latest.current()), [client, latest]);
}
