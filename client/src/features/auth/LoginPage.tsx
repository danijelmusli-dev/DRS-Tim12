import { zodResolver } from '@hookform/resolvers/zod';
import { useState } from 'react';
import { useForm } from 'react-hook-form';
import { Link, Navigate, useLocation, useNavigate } from 'react-router';
import { ApiError } from '../../app/api/errors';
import { LOGIN_PATH } from '../../app/useLoginRedirect';
import { ErrorMessage, Spinner, TextField } from '../../shared/components';
import { applyServerErrors } from '../../shared/forms/applyServerErrors';
import { lockSeconds } from './authApi';
import { lockedMessage } from './lockMessage';
import { clearPasswordChanged, wasPasswordChanged } from './passwordNotice';
import { HOME_PATH, REGISTER_PATH } from './paths';
import { loginSchema, type LoginData, type LoginInput } from './validation';
import { useAuth } from './useAuth';

const FIELDS = ['email', 'password'] as const;

interface LoginLocationState {
  from?: { pathname: string; search?: string };
  registered?: boolean;
}

const AUTH_PAGES = [LOGIN_PATH, REGISTER_PATH];

/** Where to go after logging in: the page the visitor was sent away from, if it is a safe in-app path. */
function destinationAfterLogin(state: LoginLocationState | null): string {
  const from = state?.from;
  const pathname = from?.pathname;
  if (
    !pathname ||
    !pathname.startsWith('/') ||
    pathname.startsWith('//') ||
    AUTH_PAGES.includes(pathname)
  ) {
    return HOME_PATH;
  }
  return `${pathname}${from?.search ?? ''}`;
}

export function LoginPage() {
  const { user, isLoading, login } = useAuth();
  const navigate = useNavigate();
  const state = useLocation().state as LoginLocationState | null;
  const [formError, setFormError] = useState<string | null>(null);
  const [passwordChanged] = useState(wasPasswordChanged);
  const {
    register,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<LoginInput, unknown, LoginData>({ resolver: zodResolver(loginSchema) });

  if (isLoading) return <Spinner />;
  if (user) return <Navigate to={destinationAfterLogin(state)} replace />;

  const onSubmit = async ({ email, password }: LoginData) => {
    setFormError(null);
    try {
      await login(email, password);
      clearPasswordChanged();
      await navigate(destinationAfterLogin(state), { replace: true });
    } catch (error) {
      if (error instanceof ApiError && error.status === 423) {
        setFormError(lockedMessage(lockSeconds(error)));
      } else {
        setFormError(applyServerErrors(error, FIELDS, setError));
      }
    }
  };

  return (
    <section>
      <h1>Prijava</h1>
      {state?.registered && <p role="status">Nalog je napravljen. Prijavite se.</p>}
      {passwordChanged && <p role="status">Lozinka je promenjena. Prijavite se novom lozinkom.</p>}
      <form onSubmit={(event) => void handleSubmit(onSubmit)(event)} noValidate>
        <ErrorMessage message={formError} />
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
          autoComplete="current-password"
          error={errors.password?.message}
          {...register('password')}
        />
        <button type="submit" disabled={isSubmitting}>
          Prijavi se
        </button>
      </form>
      <p>
        Nemate nalog? <Link to={REGISTER_PATH}>Registrujte se</Link>
      </p>
    </section>
  );
}
