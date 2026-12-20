import { useRef, useState } from 'react';
import { ApiError, UNKNOWN_MESSAGE } from '../../app/api/errors';
import { ErrorMessage } from '../../shared/components';
import type { User } from '../auth/types';
import { useAuth } from '../auth/useAuth';
import { avatarSrc, removeAvatar, uploadAvatar } from './profileApi';
import { AVATAR_TYPES, avatarProblem } from './validation';

const STALE_VIEW_MESSAGE = 'Slika je sačuvana, ali prikaz nije osvežen. Osvežite stranicu.';
const STATUS_PAYLOAD_TOO_LARGE = 413;
const STATUS_UNSUPPORTED_TYPE = 415;

function uploadMessage(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.status === STATUS_PAYLOAD_TOO_LARGE) return 'Slika može imati najviše 5 MB.';
    if (error.status === STATUS_UNSUPPORTED_TYPE)
      return 'Dozvoljene su samo JPEG, PNG i WebP slike.';
    return error.message;
  }
  return UNKNOWN_MESSAGE;
}

/** Profile picture: preview, upload (REQ-21) and removal. */
export function AvatarSection({ user }: { user: User }) {
  const { refreshUser } = useAuth();
  const input = useRef<HTMLInputElement>(null);
  const [error, setError] = useState<string | null>(null);
  const [isBusy, setIsBusy] = useState(false);

  const run = async (action: () => Promise<unknown>) => {
    setError(null);
    setIsBusy(true);
    try {
      await action();
      try {
        await refreshUser();
      } catch {
        setError(STALE_VIEW_MESSAGE); // the change itself succeeded
      }
    } catch (failure) {
      setError(uploadMessage(failure));
    } finally {
      setIsBusy(false);
      if (input.current) input.current.value = '';
    }
  };

  const onFileChosen = (file: File | undefined) => {
    if (!file) return;
    const problem = avatarProblem(file);
    if (problem) {
      setError(problem);
      if (input.current) input.current.value = '';
      return;
    }
    void run(() => uploadAvatar(file));
  };

  return (
    <section aria-labelledby="avatar-heading">
      <h2 id="avatar-heading">Profilna slika</h2>
      {user.avatar_url ? (
        <img
          src={avatarSrc(user.avatar_url)}
          alt="Vaša profilna slika"
          width={128}
          height={128}
          className="avatar"
        />
      ) : (
        <p>Nemate profilnu sliku.</p>
      )}
      <ErrorMessage message={error} />
      <label htmlFor="avatar-input">Izaberite sliku (JPEG, PNG ili WebP, do 5 MB)</label>
      <input
        id="avatar-input"
        ref={input}
        type="file"
        accept={AVATAR_TYPES.join(',')}
        disabled={isBusy}
        onChange={(event) => {
          onFileChosen(event.target.files?.[0]);
        }}
      />
      {user.avatar_url && (
        <button
          type="button"
          disabled={isBusy}
          onClick={() => {
            void run(removeAvatar);
          }}
        >
          Ukloni sliku
        </button>
      )}
    </section>
  );
}
