import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { useLocation } from 'react-router';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '../../app/api/errors';
import { hiker, renderAt } from '../auth/testUtils';
import { ProfilePage } from './ProfilePage';
import { removeAvatar, updateProfile, uploadAvatar } from './profileApi';

vi.mock('./profileApi', async (importOriginal) => ({
  ...(await importOriginal<typeof import('./profileApi')>()),
  updateProfile: vi.fn(),
  uploadAvatar: vi.fn(),
  removeAvatar: vi.fn(),
}));

/** Stands in for the login page: the mocked auth state keeps the user logged in, so the real one would redirect. */
function LoginStub() {
  const state = useLocation().state as { passwordChanged?: boolean } | null;
  return <p role="status">{state?.passwordChanged ? 'Lozinka je promenjena' : 'login'}</p>;
}

const routes = [
  { path: '/profile', element: <ProfilePage /> },
  { path: '/login', element: <LoginStub /> },
];

const refreshUser = vi.fn();
const logout = vi.fn();

function open(user = hiker) {
  return renderAt('/profile', routes, { user, refreshUser, logout });
}

async function clearAndType(label: string | RegExp, value: string) {
  const field = screen.getByLabelText(label);
  const user = userEvent.setup();
  await user.clear(field);
  if (value) await user.type(field, value);
}

const save = () => userEvent.setup().click(screen.getByRole('button', { name: 'Sačuvaj izmene' }));

beforeEach(() => {
  vi.mocked(updateProfile).mockReset();
  vi.mocked(uploadAvatar).mockReset();
  vi.mocked(removeAvatar).mockReset();
  refreshUser.mockReset().mockResolvedValue(undefined);
  logout.mockReset().mockResolvedValue(undefined);
});

describe('ProfilePage form', () => {
  it('shows a spinner while the user is loading', () => {
    renderAt('/profile', routes, { isLoading: true });
    expect(screen.getByRole('status')).toBeInTheDocument();
  });

  it('is filled with the current profile', () => {
    open();
    expect(screen.getByLabelText('Ime')).toHaveValue('Marko');
    expect(screen.getByLabelText('Email')).toHaveValue('marko@example.com');
    expect(screen.getByLabelText('Datum rođenja')).toHaveValue('1994-05-17');
    expect(screen.getByLabelText('Pol')).toHaveValue('male');
    expect(screen.getByLabelText('Broj')).toHaveValue('12a');
  });

  it('sends only the changed fields and confirms', async () => {
    vi.mocked(updateProfile).mockResolvedValue({ ...hiker, country: 'Hrvatska' });
    open();
    await clearAndType('Država', 'Hrvatska');
    await save();
    expect(await screen.findByText('Izmene su sačuvane.')).toBeInTheDocument();
    expect(updateProfile).toHaveBeenCalledWith({ country: 'Hrvatska' });
    expect(refreshUser).toHaveBeenCalledOnce();
  });

  it('still reports the save when the profile cannot be reloaded', async () => {
    vi.mocked(updateProfile).mockResolvedValue({ ...hiker, country: 'Hrvatska' });
    refreshUser.mockRejectedValue(new Error('offline'));
    open();
    await clearAndType('Država', 'Hrvatska');
    await save();
    expect(await screen.findByText(/Izmene su sačuvane\. Prikaz nije osvežen/)).toBeInTheDocument();
  });

  it('clears the confirmation when the form is edited again', async () => {
    vi.mocked(updateProfile).mockResolvedValue({ ...hiker, country: 'Hrvatska' });
    open();
    await clearAndType('Država', 'Hrvatska');
    await save();
    await screen.findByText('Izmene su sačuvane.');
    await userEvent.setup().type(screen.getByLabelText('Ulica'), 'x');
    expect(screen.queryByText('Izmene su sačuvane.')).not.toBeInTheDocument();
  });

  it('sends nothing when nothing changed', async () => {
    open();
    await save();
    expect(await screen.findByText('Izmene su sačuvane.')).toBeInTheDocument();
    expect(updateProfile).not.toHaveBeenCalled();
  });

  it('blocks an invalid email before any request', async () => {
    open();
    await clearAndType('Email', 'nope');
    await save();
    expect(await screen.findByText('Unesite ispravnu email adresu.')).toBeInTheDocument();
    expect(updateProfile).not.toHaveBeenCalled();
  });

  it('asks for the current password when the email changes', async () => {
    open();
    await clearAndType('Email', 'novi@example.com');
    await save();
    expect(await screen.findByText(/Unesite trenutnu lozinku/)).toBeInTheDocument();
    expect(updateProfile).not.toHaveBeenCalled();
  });

  it('changes the email together with the current password', async () => {
    vi.mocked(updateProfile).mockResolvedValue({ ...hiker, email: 'novi@example.com' });
    open();
    await clearAndType('Email', 'novi@example.com');
    await clearAndType(/Trenutna lozinka/, 'lozinka123');
    await save();
    await waitFor(() =>
      expect(updateProfile).toHaveBeenCalledWith({
        email: 'novi@example.com',
        current_password: 'lozinka123',
      }),
    );
  });

  it('shows a taken email under the email field (409)', async () => {
    vi.mocked(updateProfile).mockRejectedValue(
      new ApiError(409, 'CONFLICT', 'This email is already registered.'),
    );
    open();
    await clearAndType('Email', 'zauzet@example.com');
    await clearAndType(/Trenutna lozinka/, 'lozinka123');
    await save();
    expect(await screen.findByText('Ovaj email je već registrovan.')).toBeInTheDocument();
  });

  it('shows a wrong current password under its field (422)', async () => {
    vi.mocked(updateProfile).mockRejectedValue(
      new ApiError(422, 'VALIDATION_ERROR', 'Invalid data.', {
        current_password: ['Current password is incorrect.'],
      }),
    );
    open();
    await clearAndType('Email', 'novi@example.com');
    await clearAndType(/Trenutna lozinka/, 'pogresna1');
    await save();
    expect(await screen.findByText('Current password is incorrect.')).toBeInTheDocument();
  });

  it('shows a server error for the new password under the new password field', async () => {
    vi.mocked(updateProfile).mockRejectedValue(
      new ApiError(422, 'VALIDATION_ERROR', 'Invalid data.', { password: ['Too weak.'] }),
    );
    open();
    await clearAndType(/Nova lozinka/, 'novaLozinka9');
    await clearAndType(/Trenutna lozinka/, 'lozinka123');
    await save();
    expect(await screen.findByText('Too weak.')).toBeInTheDocument();
  });

  it('tells how long the account is locked (423)', async () => {
    vi.mocked(updateProfile).mockRejectedValue(
      new ApiError(423, 'ACCOUNT_LOCKED', 'Locked.', undefined, {
        error: { code: 'ACCOUNT_LOCKED', message: 'Locked.', retry_after_seconds: 842 },
      }),
    );
    open();
    await clearAndType('Email', 'novi@example.com');
    await clearAndType(/Trenutna lozinka/, 'pogresna1');
    await save();
    expect(await screen.findByRole('alert')).toHaveTextContent('14 min 2 s');
  });

  it('logs out and goes to login after a password change', async () => {
    vi.mocked(updateProfile).mockResolvedValue(hiker);
    const router = open();
    await clearAndType(/Nova lozinka/, 'novaLozinka9');
    await clearAndType(/Trenutna lozinka/, 'lozinka123');
    await save();
    await waitFor(() => expect(router.state.location.pathname).toBe('/login'));
    expect(updateProfile).toHaveBeenCalledWith({
      password: 'novaLozinka9',
      current_password: 'lozinka123',
    });
    expect(logout).toHaveBeenCalledOnce();
    expect(refreshUser).not.toHaveBeenCalled();
    expect(screen.getByRole('status')).toHaveTextContent('Lozinka je promenjena');
  });
});

describe('ProfilePage picture', () => {
  const png = () => new File(['x'], 'me.png', { type: 'image/png' });

  it('says there is no picture and offers no removal', () => {
    open();
    expect(screen.getByText('Nemate profilnu sliku.')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Ukloni sliku' })).not.toBeInTheDocument();
  });

  it('uploads a chosen image and refreshes the user', async () => {
    vi.mocked(uploadAvatar).mockResolvedValue({ ...hiker, avatar_url: '/api/images/9' });
    open();
    const file = png();
    await userEvent.setup().upload(screen.getByLabelText(/Izaberite sliku/), file);
    await waitFor(() => expect(uploadAvatar).toHaveBeenCalledWith(file));
    await waitFor(() => expect(refreshUser).toHaveBeenCalledOnce());
  });

  it('rejects a wrong type on the client without a request', async () => {
    open();
    const gif = new File(['x'], 'a.gif', { type: 'image/gif' });
    await userEvent
      .setup({ applyAccept: false })
      .upload(screen.getByLabelText(/Izaberite sliku/), gif);
    expect(await screen.findByRole('alert')).toHaveTextContent('JPEG, PNG i WebP');
    expect(uploadAvatar).not.toHaveBeenCalled();
  });

  it('shows the server message for a too large image (413)', async () => {
    vi.mocked(uploadAvatar).mockRejectedValue(new ApiError(413, 'PAYLOAD_TOO_LARGE', 'Too big.'));
    open();
    await userEvent.setup().upload(screen.getByLabelText(/Izaberite sliku/), png());
    expect(await screen.findByRole('alert')).toHaveTextContent('najviše 5 MB');
    expect(refreshUser).not.toHaveBeenCalled();
  });

  it('tells the user when the picture is saved but the profile cannot be reloaded', async () => {
    vi.mocked(uploadAvatar).mockResolvedValue({ ...hiker, avatar_url: '/api/images/9' });
    refreshUser.mockRejectedValue(new Error('offline'));
    open();
    await userEvent.setup().upload(screen.getByLabelText(/Izaberite sliku/), png());
    expect(await screen.findByRole('alert')).toHaveTextContent('Slika je sačuvana');
  });

  it('shows an error when removing the picture fails', async () => {
    vi.mocked(removeAvatar).mockRejectedValue(new ApiError(500, 'INTERNAL_ERROR', 'Server error.'));
    open({ ...hiker, avatar_url: '/api/images/9' });
    await userEvent.setup().click(screen.getByRole('button', { name: 'Ukloni sliku' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Server error.');
    expect(refreshUser).not.toHaveBeenCalled();
  });

  it('shows the current picture from the API host and removes it', async () => {
    vi.mocked(removeAvatar).mockResolvedValue(undefined);
    open({ ...hiker, avatar_url: '/api/images/9' });
    expect(screen.getByAltText('Vaša profilna slika')).toHaveAttribute(
      'src',
      'http://api.test/api/images/9',
    );
    await userEvent.setup().click(screen.getByRole('button', { name: 'Ukloni sliku' }));
    await waitFor(() => expect(removeAvatar).toHaveBeenCalledOnce());
    await waitFor(() => expect(refreshUser).toHaveBeenCalledOnce());
  });
});
