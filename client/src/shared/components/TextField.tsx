import type { ComponentProps } from 'react';
import { Field } from './Field';

export type TextFieldProps = Omit<ComponentProps<'input'>, 'id'> & {
  label: string;
  error?: string | undefined;
};

/** Labelled input. Accepts `ref`, so it works with react-hook-form's `register`. */
export function TextField({ label, error, ...inputProps }: TextFieldProps) {
  return (
    <Field label={label} error={error}>
      {(control) => <input {...inputProps} {...control} />}
    </Field>
  );
}
