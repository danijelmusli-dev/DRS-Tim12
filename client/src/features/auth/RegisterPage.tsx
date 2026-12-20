import { zodResolver } from '@hookform/resolvers/zod';
import { useState } from 'react';
import { useForm } from 'react-hook-form';
import { Link, Navigate, useNavigate } from 'react-router';
import { ApiError } from '../../app/api/errors';
import { LOGIN_PATH } from '../../app/useLoginRedirect';
import { ErrorMessage, Field, TextField } from '../../shared/components';
import { applyServerErrors } from '../../shared/forms/applyServerErrors';
import { CONFLICT, registerRequest } from './authApi';
import { HOME_PATH } from './paths';
import { useAuth } from './useAuth';
import {
  GENDERS,
  registrationSchema,
  todayIso,
  EARLIEST_BIRTH_DATE,
  type RegistrationData,
  type RegistrationInput,
} from './validation';

const FIELDS = [
  'first_name',
  'last_name',
  'email',
  'password',
  'birth_date',
  'gender',
  'country',
  'street',
  'street_number',
] as const;

const GENDER_LABELS = { male: 'Muški', female: 'Ženski', other: 'Drugo' } as const;

export function RegisterPage() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const [formError, setFormError] = useState<string | null>(null);
  const {
    register,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<RegistrationInput, unknown, RegistrationData>({
    resolver: zodResolver(registrationSchema),
    defaultValues: { gender: undefined },
  });

  if (user) return <Navigate to={HOME_PATH} replace />;

  const onSubmit = async (data: RegistrationData) => {
    setFormError(null);
    try {
      await registerRequest(data);
      await navigate(LOGIN_PATH, { replace: true, state: { registered: true } });
    } catch (error) {
      if (error instanceof ApiError && error.code === CONFLICT) {
        setError('email', { type: 'server', message: 'Ovaj email je već registrovan.' });
      } else {
        setFormError(applyServerErrors(error, FIELDS, setError));
      }
    }
  };

  return (
    <section>
      <h1>Registracija</h1>
      <form onSubmit={(event) => void handleSubmit(onSubmit)(event)} noValidate>
        <ErrorMessage message={formError} />
        <TextField
          label="Ime"
          autoComplete="given-name"
          error={errors.first_name?.message}
          {...register('first_name')}
        />
        <TextField
          label="Prezime"
          autoComplete="family-name"
          error={errors.last_name?.message}
          {...register('last_name')}
        />
        <TextField
          label="Email"
          type="email"
          autoComplete="email"
          error={errors.email?.message}
          {...register('email')}
        />
        <TextField
          label="Lozinka"
          type="password"
          autoComplete="new-password"
          error={errors.password?.message}
          {...register('password')}
        />
        <TextField
          label="Datum rođenja"
          type="date"
          min={EARLIEST_BIRTH_DATE}
          max={todayIso()}
          autoComplete="bday"
          error={errors.birth_date?.message}
          {...register('birth_date')}
        />
        <Field label="Pol" error={errors.gender?.message}>
          {(control) => (
            <select defaultValue="" {...control} {...register('gender')}>
              <option value="" disabled>
                Izaberite
              </option>
              {GENDERS.map((gender) => (
                <option key={gender} value={gender}>
                  {GENDER_LABELS[gender]}
                </option>
              ))}
            </select>
          )}
        </Field>
        <TextField
          label="Država"
          autoComplete="country-name"
          error={errors.country?.message}
          {...register('country')}
        />
        <TextField
          label="Ulica"
          autoComplete="address-line1"
          error={errors.street?.message}
          {...register('street')}
        />
        <TextField
          label="Broj"
          error={errors.street_number?.message}
          {...register('street_number')}
        />
        <button type="submit" disabled={isSubmitting}>
          Registruj se
        </button>
      </form>
      <p>
        Već imate nalog? <Link to={LOGIN_PATH}>Prijavite se</Link>
      </p>
    </section>
  );
}
