import { expect, it, vi } from 'vitest';
import { ApiError } from '../../app/api/errors';
import { applyServerErrors } from './applyServerErrors';

type Form = { name: string };
const fields = ['name'] as const;

it('puts field errors on the form', () => {
  const setError = vi.fn();
  const error = new ApiError(422, 'VALIDATION_ERROR', 'Invalid', { name: ['Too short.'] });
  expect(applyServerErrors<Form>(error, fields, setError)).toBeNull();
  expect(setError).toHaveBeenCalledWith('name', { type: 'server', message: 'Too short.' });
});

it('returns the message for errors that belong to no field', () => {
  const setError = vi.fn();
  const error = new ApiError(422, 'VALIDATION_ERROR', 'Invalid', { other: ['Bad.'] });
  expect(applyServerErrors<Form>(error, fields, setError)).toBe('Invalid');
  expect(setError).not.toHaveBeenCalled();
});

it('returns a generic message for unknown errors', () => {
  expect(applyServerErrors<Form>(new Error('secret'), fields, vi.fn())).not.toContain('secret');
});

it('falls back to the message when the details of a field are not a list', () => {
  const setError = vi.fn();
  const details = { name: { '0': ['Bad.'] } } as unknown as Record<string, string[]>;
  const error = new ApiError(422, 'VALIDATION_ERROR', 'Invalid', details);
  expect(applyServerErrors<Form>(error, fields, setError)).toBe('Invalid');
  expect(setError).not.toHaveBeenCalled();
});
