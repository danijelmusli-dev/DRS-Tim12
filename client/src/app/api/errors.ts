import { isAxiosError, isCancel } from 'axios';
import type { ErrorEnvelope, FieldErrors } from './types';

const NETWORK_MESSAGE = 'Server nije dostupan. Proverite vezu i pokušajte ponovo.';
export const UNKNOWN_MESSAGE = 'Došlo je do greške. Pokušajte ponovo.';

/** The only error shape screens have to handle. */
export class ApiError extends Error {
  readonly status: number | null;
  readonly code: string;
  readonly details: FieldErrors | undefined;
  /** Raw response body, for endpoint specific fields. */
  readonly body: unknown;

  constructor(
    status: number | null,
    code: string,
    message: string,
    details?: FieldErrors,
    body?: unknown,
  ) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
    this.details = details;
    this.body = body;
  }
}

function isErrorEnvelope(body: unknown): body is ErrorEnvelope {
  const error = (body as Partial<ErrorEnvelope> | null | undefined)?.error;
  return typeof error?.code === 'string' && typeof error.message === 'string';
}

/** Failed file downloads arrive as a Blob even though the body is JSON. */
async function readBody(body: unknown): Promise<unknown> {
  if (!(body instanceof Blob)) return body;
  try {
    return JSON.parse(await body.text()) as unknown;
  } catch {
    return body;
  }
}

/** Converts a failed request into an ApiError. Cancellations are returned unchanged. */
export async function toApiError(error: unknown): Promise<unknown> {
  if (isCancel(error)) return error;
  if (!isAxiosError(error)) return new ApiError(null, 'UNKNOWN', UNKNOWN_MESSAGE);
  const { response } = error;
  if (!response) return new ApiError(null, 'NETWORK_ERROR', NETWORK_MESSAGE);

  const body = await readBody(response.data);
  if (!isErrorEnvelope(body)) {
    return new ApiError(response.status, 'UNKNOWN', UNKNOWN_MESSAGE, undefined, body);
  }
  const { code, message, details } = body.error;
  return new ApiError(response.status, code, message, details, body);
}
