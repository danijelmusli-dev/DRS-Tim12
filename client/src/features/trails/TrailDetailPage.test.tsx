import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '../../app/api/errors';
import { hiker, renderAt } from '../auth/testUtils';
import type { User } from '../auth/types';
import { TrailDetailPage } from './TrailDetailPage';
import { trail } from './testData';
import { deleteTrail, getTrail } from './trailsApi';

vi.mock('./trailsApi', async (importOriginal) => ({
  ...(await importOriginal<typeof import('./trailsApi')>()),
  getTrail: vi.fn(),
  deleteTrail: vi.fn(),
}));

const owner: User = { ...hiker, id: trail.author.id, role: 'author' };
const otherAuthor: User = { ...hiker, id: 99, role: 'author' };
const admin: User = { ...hiker, id: 1, role: 'admin' };
// A hiker whose id equals the author's: the role decides, not only the id.
const hikerWithSameId: User = { ...hiker, id: trail.author.id };

const routes = [
  { path: '/', element: <p>Početna</p> },
  { path: '/trails/:trailId', element: <TrailDetailPage /> },
];

function open(user: User | null, path = '/trails/7') {
  return renderAt(path, routes, { user });
}

beforeEach(() => {
  vi.mocked(getTrail).mockReset().mockResolvedValue(trail);
  vi.mocked(deleteTrail).mockReset().mockResolvedValue(undefined);
});

describe('TrailDetailPage', () => {
  it('shows every field of the trail', async () => {
    open(hiker);
    expect(await screen.findByRole('heading', { name: 'Uspon na Midžor' })).toBeInTheDocument();
    const facts = screen.getByText('Masiv').closest('dl');
    expect(facts).toHaveTextContent('Stara planina');
    expect(facts).toHaveTextContent('Uspon na vrh');
    expect(facts).toHaveTextContent('Zahtevna');
    expect(facts).toHaveTextContent('14.2 km');
    expect(facts).toHaveTextContent('980 m');
    expect(facts).toHaveTextContent('2169 m');
    expect(facts).toHaveTextContent('43.3953, 22.6783');
    expect(facts).toHaveTextContent('Leto');
    expect(facts).toHaveTextContent('Rano jutro');
    expect(facts).toHaveTextContent('6 h 30 min');
    expect(facts).toHaveTextContent('4.50 (8)');
    expect(facts).toHaveTextContent('Jovan Petrović');
    expect(screen.getByText('Markirana')).toBeInTheDocument();
    expect(screen.getByText('Izvor vode')).toBeInTheDocument();
    expect(screen.getByText('Od doma do sedla.')).toBeInTheDocument();
    expect(screen.getByText('Grebenom do vrha.')).toBeInTheDocument();
    expect(screen.getByText(/Planinarske cipele/)).toBeInTheDocument();
  });

  it('keeps the places for the weather, the logs and the follow button', async () => {
    open(hiker);
    await screen.findByRole('heading', { name: 'Uspon na Midžor' });
    expect(screen.getByTestId('weather-widget')).toBeInTheDocument();
    expect(screen.getByTestId('trail-logs')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Follow' })).toBeInTheDocument();
  });

  it('shows the photo when there is one', async () => {
    vi.mocked(getTrail).mockResolvedValue({ ...trail, image_url: '/api/images/9' });
    open(hiker);
    const image = await screen.findByAltText('Fotografija staze Uspon na Midžor');
    expect(image.getAttribute('src')).toMatch(/\/api\/images\/9$/);
  });

  it('shows the edit and delete buttons to the author of the trail', async () => {
    open(owner);
    expect(await screen.findByRole('link', { name: 'Izmeni stazu' })).toHaveAttribute(
      'href',
      '/trails/7/edit',
    );
    expect(screen.getByRole('button', { name: 'Obriši stazu' })).toBeInTheDocument();
  });

  it.each([
    ['another author', otherAuthor],
    ['an admin', admin],
    ['a hiker with the same id', hikerWithSameId],
    ['nobody logged in', null],
  ])('hides the edit and delete buttons from %s', async (_name, user) => {
    open(user);
    await screen.findByRole('heading', { name: 'Uspon na Midžor' });
    expect(screen.queryByRole('link', { name: 'Izmeni stazu' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Obriši stazu' })).not.toBeInTheDocument();
  });

  it('asks before deleting and then returns to the list', async () => {
    const router = open(owner);
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Obriši stazu' }));
    expect(screen.getByRole('heading', { name: 'Brisanje staze' })).toBeInTheDocument();
    expect(deleteTrail).not.toHaveBeenCalled();
    await user.click(screen.getByRole('button', { name: 'Da, obriši' }));
    await waitFor(() => {
      expect(router.state.location.pathname).toBe('/');
    });
    expect(deleteTrail).toHaveBeenCalledWith(7);
  });

  it('does nothing when the author backs out', async () => {
    const router = open(owner);
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Obriši stazu' }));
    await user.click(screen.getByRole('button', { name: 'Odustani' }));
    expect(deleteTrail).not.toHaveBeenCalled();
    expect(router.state.location.pathname).toBe('/trails/7');
    expect(screen.queryByRole('heading', { name: 'Brisanje staze' })).not.toBeInTheDocument();
  });

  it('keeps the trail and shows the message when the delete fails', async () => {
    vi.mocked(deleteTrail).mockRejectedValue(new ApiError(403, 'FORBIDDEN', 'Nemate pravo.'));
    const router = open(owner);
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Obriši stazu' }));
    await user.click(screen.getByRole('button', { name: 'Da, obriši' }));
    expect(await screen.findByText('Nemate pravo.')).toBeInTheDocument();
    expect(router.state.location.pathname).toBe('/trails/7');
    expect(screen.getByRole('button', { name: 'Da, obriši' })).toBeEnabled();
  });

  it('shows "not found" for a trail that does not exist', async () => {
    vi.mocked(getTrail).mockRejectedValue(new ApiError(404, 'NOT_FOUND', 'Trail not found.'));
    open(hiker);
    expect(
      await screen.findByRole('heading', { name: 'Stranica nije pronađena' }),
    ).toBeInTheDocument();
  });

  it('shows other errors with a retry button', async () => {
    vi.mocked(getTrail).mockRejectedValueOnce(
      new ApiError(null, 'NETWORK_ERROR', 'Server nije dostupan.'),
    );
    open(hiker);
    expect(await screen.findByText('Server nije dostupan.')).toBeInTheDocument();
    await userEvent.setup().click(screen.getByRole('button', { name: 'Pokušaj ponovo' }));
    expect(await screen.findByRole('heading', { name: 'Uspon na Midžor' })).toBeInTheDocument();
  });

  it.each(['abc', '0', '-1', '1.5'])('does not ask the server for /trails/%s', (id) => {
    open(hiker, `/trails/${id}`);
    expect(screen.getByRole('heading', { name: 'Stranica nije pronađena' })).toBeInTheDocument();
    expect(getTrail).not.toHaveBeenCalled();
  });
});
