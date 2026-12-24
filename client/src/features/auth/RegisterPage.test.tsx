import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '../../app/api/errors';
import { registerRequest } from './authApi';
import { LoginPage } from './LoginPage';
import { RegisterPage } from './RegisterPage';
import { hiker, renderAt } from './testUtils';

vi.mock('./authApi', async (importOriginal) => ({
  ...(await importOriginal<typeof import('./authApi')>()),
  registerRequest: vi.fn(),
}));

const routes = [
  { path: '/register', element: <RegisterPage /> },
  { path: '/login', element: <LoginPage /> },
  { path: '/', element: <p>home</p> },
];

async function fillValid(overrides: Record<string, string> = {}) {
  const user = userEvent.setup();
  const values: Record<string, string> = {
    Ime: 'Marko',
    Prezime: 'Marković',
    Email: 'marko@example.com',
    Lozinka: 'lozinka123',
    'Datum rođenja': '1994-05-17',
    Država: 'Srbija',
    Ulica: 'Knez Mihailova',
    Broj: '12a',
    ...overrides,
  };
  for (const [label, value] of Object.entries(values)) {
    const field = screen.getByLabelText(label);
    await user.clear(field);
    if (value) {
      await user.click(field);
      await user.paste(value);
    }
  }
  await user.selectOptions(screen.getByLabelText('Pol'), 'male');
  await user.click(screen.getByRole('button', { name: 'Registruj se' }));
}

describe('RegisterPage', () => {
  beforeEach(() => {
    vi.mocked(registerRequest).mockReset();
  });

  it('does not send a request with invalid data and marks every wrong field', async () => {
    renderAt('/register', routes);
    await fillValid({ Email: 'nope', Lozinka: 'kratka', 'Datum rođenja': '' });
    expect(await screen.findByText('Unesite ispravnu email adresu.')).toBeInTheDocument();
    expect(screen.getByText(/Lozinka mora imati 8 do 128 znakova/)).toBeInTheDocument();
    expect(registerRequest).not.toHaveBeenCalled();
  });

  it('asks for the gender', async () => {
    renderAt('/register', routes);
    await userEvent.setup().click(screen.getByRole('button', { name: 'Registruj se' }));
    expect(await screen.findByText('Izaberite pol.')).toBeInTheDocument();
  });

  it('registers, then shows the login page with a confirmation', async () => {
    vi.mocked(registerRequest).mockResolvedValue(hiker);
    const router = renderAt('/register', routes);
    await fillValid();
    await waitFor(() => expect(router.state.location.pathname).toBe('/login'));
    expect(await screen.findByRole('status')).toHaveTextContent('Nalog je napravljen');
    expect(registerRequest).toHaveBeenCalledWith(
      expect.objectContaining({ email: 'marko@example.com', gender: 'male', street_number: '12a' }),
    );
  });

  it('shows a taken email under the email field (409)', async () => {
    vi.mocked(registerRequest).mockRejectedValue(
      new ApiError(409, 'CONFLICT', 'This email is already registered.'),
    );
    renderAt('/register', routes);
    await fillValid();
    expect(await screen.findByText('Ovaj email je već registrovan.')).toBeInTheDocument();
  });

  it('puts server field errors under their fields (422)', async () => {
    vi.mocked(registerRequest).mockRejectedValue(
      new ApiError(422, 'VALIDATION_ERROR', 'Invalid data.', { country: ['Too long.'] }),
    );
    renderAt('/register', routes);
    await fillValid();
    expect(await screen.findByText('Too long.')).toBeInTheDocument();
  });
});
