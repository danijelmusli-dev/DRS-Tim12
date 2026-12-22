// Event names and payloads, exactly as in docs/contracts/websocket-events.md §4 and §5. Owner: C3.

export type WeatherCondition = 'sunny' | 'cloudy' | 'rain' | 'snow' | 'fog';
export type NotificationType = 'trail_log' | 'storm_alert';

/** §5.1 `role_request.created`. */
export interface RoleRequestCreatedPayload {
  request_id: number;
  user: { id: number; first_name: string; last_name: string; email: string };
  status: 'pending';
  created_at: string;
  occurred_at: string;
}

/** §5.2 `role_request.reviewed`. */
export interface RoleRequestReviewedPayload {
  request_id: number;
  user_id: number;
  status: 'approved' | 'rejected';
  /** `null` when approved. */
  rejection_reason: string | null;
  reviewed_by: number;
  reviewed_at: string;
  occurred_at: string;
}

/** §5.3 `trail.log.created`. */
export interface TrailLogCreatedPayload {
  trail_id: number;
  log: {
    id: number;
    user: { id: number; first_name: string; last_name: string };
    /** ISO date. */
    traversed_on: string;
    duration_min: number;
    distance_km: number;
    weather_condition: WeatherCondition;
    image_url: string | null;
    created_at: string;
  };
  is_new_record: boolean;
  occurred_at: string;
}

/** One item of `GET /api/notifications` (api/notifications.md). */
export interface NotificationItem {
  id: number;
  type: NotificationType;
  trail_id: number | null;
  log_id: number | null;
  /** Plain text. Never render it as HTML. */
  message: string;
  payload: Record<string, unknown>;
  is_read: boolean;
  read_at: string | null;
  created_at: string;
}

/** §5.4 `notification.created`. The only event that shows a toast. */
export interface NotificationCreatedPayload {
  notification: NotificationItem;
  unread_count: number;
  occurred_at: string;
}

/** §5.5 `storm.alert`. */
export interface StormAlertPayload {
  trail_id: number;
  trail_name: string;
  event_type: string;
  starts_at: string;
  ends_at: string;
  occurred_at: string;
}

/** Server -> client events (§5, §7) and their payloads. */
export interface ServerEventMap {
  'role_request.created': RoleRequestCreatedPayload;
  'role_request.reviewed': RoleRequestReviewedPayload;
  'trail.log.created': TrailLogCreatedPayload;
  'notification.created': NotificationCreatedPayload;
  'storm.alert': StormAlertPayload;
}

export type ServerEventName = keyof ServerEventMap;

/** Client -> server events (§4): the only two the client may send. */
export const TRAIL_SUBSCRIBE = 'trail.subscribe';
export const TRAIL_UNSUBSCRIBE = 'trail.unsubscribe';

export interface TrailRoomPayload {
  trail_id: number;
}

export type SubscribeErrorCode =
  'NOT_FOUND' | 'VALIDATION_ERROR' | 'UNAUTHORIZED' | 'SERVICE_UNAVAILABLE';

/** Ack of `trail.subscribe` / `trail.unsubscribe` (§4). */
export type TrailRoomAck =
  { ok: true } | { ok: false; error: { code: SubscribeErrorCode; message: string } };

/** `data` of `connect_error` when the handshake is refused (§3). */
export const UNAUTHORIZED_CODE = 'UNAUTHORIZED';
