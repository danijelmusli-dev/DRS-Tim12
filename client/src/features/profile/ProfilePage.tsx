import { zodResolver } from '@hookform/resolvers/zod';
import { useMemo, useState } from 'react';
import { useForm } from 'react-hook-form';
import { useNavigate } from 'react-router';
import { ApiError } from '../../app/api/errors';
import { LOGIN_PATH } from '../../app/useLoginRedirect';
import { ErrorMessage, Field, Spinner, TextField } from '../../shared/components';
import { applyServerErrors } from '../../shared/forms/applyServerErrors';
import { CONFLICT, lockSeconds } from '../auth/authApi';
import { lockedMessage } from '../auth/lockMessage';
import type { User } from '../auth/types';
import { useAuth } from '../auth/useAuth';
import { EARLIEST_BIRTH_DATE, GENDERS, todayIso } from '../auth/validation';
import { AvatarSection } from './AvatarSection';
import { buildChanges, updateProfile } from './profileApi';
import { createProfileSchema, type ProfileData, type ProfileInput } from './validation';

const FIELDS = [
  'first_name',
  'last_name',
  'email',
  'birth_date',
  'gender',
  'country',
  'street',
  'street_number',
  'current_password',
] as const;

/** The server names the new password `password`; the form calls it `new_password`. */
const SERVER_FIELD_ALIASES: Record<string, string> = { password: 'new_password' };

const GENDER_LABELS = { male: 'Muški', female: 'Ženski', other: 'Drugo' } as const;
const STATUS_LOCKED = 423;
const SAVED_MESSAGE = 'Izmene su sačuvane.';

function toFormValues(user: User): ProfileInput {
  return {
    first_name: user.first_name,
    last_name: user.last_name,
    email: user.email,
    birth_date: user.birth_date,
    gender: user.gender,
    country: user.country,
    street: user.street,
    street_number: user.street_number,
    new_password: '',
    current_password: '',
  };
}

/** Renames server field names to the form's before they are shown under the fields. */
function withFormFieldNames(error: unknown): unknown {
  if (!(error instanceof ApiError) || !error.details) return error;
  const details = Object.fromEntries(
    Object.entries(error.details).map(([name, messages]) => [
      SERVER_FIELD_ALIASES[name] ?? name,
      messages,
    ]),
  );
  return new ApiError(error.status, error.code, error.message, details, error.body);
}

function ProfileForm({ user }: { user: User }) {
  const { logout, refreshUser } = useAuth();
  const navigate = useNavigate();
  const [formError, setFormError] = useState<string | null>(null);
  const [notice, setNotice] = useState('');
  const schema = useMemo(() => createProfileSchema(user.email), [user.email]);
  const {
    register,
    handleSubmit,
    setError,
    reset,
    formState: { errors, isSubmitting },
  } = useForm<ProfileInput, unknown, ProfileData>({
    resolver: zodResolver(schema),
    defaultValues: toFormValues(user),
  });

  const onSubmit = async (data: ProfileData) => {
    setFormError(null);
    setNotice('');
    const changes = buildChanges(user, data);
    if (Object.keys(changes).length === 0) {
      setNotice(SAVED_MESSAGE);
      return;
    }
    try {
      await updateProfile(changes);
    } catch (error) {
      if (error instanceof ApiError && error.code === CONFLICT) {
        setError('email', { type: 'server', message: 'Ovaj email je već registrovan.' });
      } else if (error instanceof ApiError && error.status === STATUS_LOCKED) {
        setFormError(lockedMessage(lockSeconds(error)));
      } else {
        setFormError(
          applyServerErrors(withFormFieldNames(error), [...FIELDS, 'new_password'], setError),
        );
      }
      return;
    }
    if (changes.password !== undefined) {
      // The server revoked this session's token: log in again with the new password.
      await logout();
      await navigate(LOGIN_PATH, { replace: true, state: { passwordChanged: true } });
      return;
    }
    let message = SAVED_MESSAGE;
    try {
      await refreshUser();
    } catch {
      message = `${SAVED_MESSAGE} Prikaz nije osvežen, osvežite stranicu.`;
    }
    reset(toFormValues({ ...user, ...data }));
    setNotice(message);
  };

  return (
    <form
      onSubmit={(event) => void handleSubmit(onSubmit)(event)}
      onChange={() => {
        setNotice('');
      }}
      noValidate
    >
      <ErrorMessage message={formError} />
      {/* Always in the page, so screen readers announce the text when it appears. */}
      <p role="status">{notice}</p>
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
          <select {...control} {...register('gender')}>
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
      <fieldset>
        <legend>Promena lozinke</legend>
        <TextField
          label="Nova lozinka (ostavite prazno da ostane ista)"
          type="password"
          autoComplete="new-password"
          error={errors.new_password?.message}
          {...register('new_password')}
        />
        <TextField
          label="Trenutna lozinka (potrebna za promenu emaila ili lozinke)"
          type="password"
          autoComplete="current-password"
          error={errors.current_password?.message}
          {...register('current_password')}
        />
      </fieldset>
      <button type="submit" disabled={isSubmitting}>
        Sačuvaj izmene
      </button>
    </form>
  );
}

/** Own profile: personal data (REQ-20) and profile picture (REQ-21). */
export function ProfilePage() {
  const { user, isLoading } = useAuth();
  if (isLoading || !user) return <Spinner />;
  return (
    <section>
      <h1>Moj profil</h1>
      <AvatarSection user={user} />
      <ProfileForm user={user} />
    </section>
  );
}
