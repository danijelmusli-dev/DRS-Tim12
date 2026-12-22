import { useCallback, useEffect, useRef, useState } from 'react';
import { useSocketEvent } from './hooks';
import './toasts.css';

export const TOAST_DURATION_MS = 6_000;
export const MAX_VISIBLE_TOASTS = 5;
const MAX_REMEMBERED_IDS = 200;

interface Toast {
  /** Notification id: one notification is one toast. */
  id: number;
  message: string;
}

/** Messages arrive from the network, so only a well-formed `notification.created` may become a toast. */
function toToast(payload: unknown): Toast | null {
  const notification = (payload as { notification?: { id?: unknown; message?: unknown } } | null)
    ?.notification;
  if (typeof notification?.id !== 'number' || typeof notification.message !== 'string') return null;
  if (notification.message.trim() === '') return null;
  return { id: notification.id, message: notification.message };
}

/** Shows a toast for `notification.created` and for no other event. The message is always rendered as text. */
export function NotificationToasts() {
  const [toasts, setToasts] = useState<Toast[]>([]);
  const timers = useRef(new Map<number, ReturnType<typeof setTimeout>>());
  const seen = useRef(new Set<number>());

  const visibleIds = useRef<number[]>([]);

  const clearTimer = useCallback((id: number) => {
    const timer = timers.current.get(id);
    if (timer) clearTimeout(timer);
    timers.current.delete(id);
  }, []);

  const dismiss = useCallback(
    (id: number) => {
      clearTimer(id);
      visibleIds.current = visibleIds.current.filter((visible) => visible !== id);
      setToasts((current) => current.filter((toast) => toast.id !== id));
    },
    [clearTimer],
  );

  useEffect(() => {
    const active = timers.current;
    return () => {
      active.forEach((timer) => clearTimeout(timer));
      active.clear();
    };
  }, []);

  useSocketEvent('notification.created', (payload) => {
    const toast = toToast(payload);
    if (!toast || seen.current.has(toast.id)) return;
    seen.current.add(toast.id);
    if (seen.current.size > MAX_REMEMBERED_IDS) {
      const oldest = seen.current.values().next().value;
      if (oldest !== undefined) seen.current.delete(oldest);
    }
    const visible = [...visibleIds.current, toast.id];
    visible.slice(0, -MAX_VISIBLE_TOASTS).forEach(clearTimer);
    visibleIds.current = visible.slice(-MAX_VISIBLE_TOASTS);
    setToasts((current) => [...current, toast].slice(-MAX_VISIBLE_TOASTS));
    timers.current.set(
      toast.id,
      setTimeout(() => dismiss(toast.id), TOAST_DURATION_MS),
    );
  });

  // The region exists before the first toast, otherwise screen readers may not announce it.
  return (
    <div className="toast-region" role="status" aria-live="polite">
      {toasts.map((toast) => (
        <div key={toast.id} className="toast">
          <p className="toast-message">{toast.message}</p>
          <button
            type="button"
            className="toast-close"
            aria-label="Zatvori obaveštenje"
            onClick={() => dismiss(toast.id)}
          >
            ×
          </button>
        </div>
      ))}
    </div>
  );
}
