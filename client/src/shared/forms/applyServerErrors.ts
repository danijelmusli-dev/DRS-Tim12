import type { FieldValues, Path, UseFormSetError } from 'react-hook-form';
import { ApiError, UNKNOWN_MESSAGE } from '../../app/api/errors';

/**
 * Puts server validation errors (REQ-69) under their form fields. Returns the message to show
 * above the form, or null when every error belongs to a field.
 */
export function applyServerErrors<T extends FieldValues>(
  error: unknown,
  fields: readonly Path<T>[],
  setError: UseFormSetError<T>,
): string | null {
  if (!(error instanceof ApiError)) return UNKNOWN_MESSAGE;

  const entries = Object.entries(error.details ?? {});
  let unmatched = entries.length === 0;
  for (const [name, messages] of entries) {
    // Nested or list fields may arrive as objects; those are reported above the form.
    const field = Array.isArray(messages) && fields.find((candidate) => candidate === name);
    if (field) setError(field, { type: 'server', message: messages.join(' ') });
    else unmatched = true;
  }
  return unmatched ? error.message : null;
}
