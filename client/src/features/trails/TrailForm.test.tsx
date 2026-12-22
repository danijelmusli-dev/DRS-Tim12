import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '../../app/api/errors';
import { hiker, renderAt } from '../auth/testUtils';
import type { User } from '../auth/types';
import { EditTrailPage, NewTrailPage } from './TrailFormPages';
import { massifs, trail } from './testData';
import {
  createTrail,
  getTrail,
  listMassifs,
  removeTrailImage,
  updateTrail,
  uploadTrailImage,
} from './trailsApi';

vi.mock('./trailsApi', async (importOriginal) => ({
  ...(await importOriginal<typeof import('./trailsApi')>()),
  createTrail: vi.fn(),
  updateTrail: vi.fn(),
  getTrail: vi.fn(),
  listMassifs: vi.fn(),
  uploadTrailImage: vi.fn(),
  removeTrailImage: vi.fn(),
}));

const author: User = { ...hiker, id: trail.author.id, role: 'author' };
const otherAuthor: User = { ...hiker, id: 99, role: 'author' };

const routes = [
  { path: '/trails/new', element: <NewTrailPage /> },
  { path: '/trails/:trailId/edit', element: <EditTrailPage /> },
  { path: '/trails/:trailId', element: <p>Detalji staze</p> },
];

const typeInto = async (label: string | RegExp, value: string) => {
  const field = screen.getByLabelText(label);
  const user = userEvent.setup();
  await user.clear(field);
  if (value) await user.type(field, value);
};

const submit = (name = 'Objavi stazu') =>
  userEvent.setup().click(screen.getByRole('button', { name }));

async function fillValidForm() {
  await typeInto('Naziv staze', 'Nova staza');
  await userEvent.setup().selectOptions(screen.getByLabelText('Masiv'), 'Kopaonik');
  await typeInto(/Dužina/, '12,5');
  await typeInto(/Ukupan uspon/, '800');
  await typeInto(/Visina vrha/, '1500');
  await typeInto(/Geografska širina/, '43.2750');
  await typeInto(/Geografska dužina/, '20.8130');
  await typeInto(/Procenjeno trajanje/, '300');
  await typeInto(/Preporučena veličina grupe/, '6');
  await typeInto('Potrebna oprema', 'Vetrovka');
  await typeInto('Deonica 1', 'Do sedla.');
}

beforeEach(() => {
  vi.mocked(listMassifs).mockReset().mockResolvedValue(massifs);
  vi.mocked(getTrail).mockReset().mockResolvedValue(trail);
  vi.mocked(createTrail)
    .mockReset()
    .mockResolvedValue({ ...trail, id: 21 });
  vi.mocked(updateTrail).mockReset().mockResolvedValue(trail);
  vi.mocked(uploadTrailImage).mockReset().mockResolvedValue('/api/images/9');
  vi.mocked(removeTrailImage).mockReset().mockResolvedValue(undefined);
});

describe('new trail form', () => {
  const open = async () => {
    const router = renderAt('/trails/new', routes, { user: author });
    await screen.findByRole('heading', { name: 'Nova staza' });
    return router;
  };

  it('refuses empty coordinates and does not call the server (REQ-24)', async () => {
    await open();
    await fillValidForm();
    await typeInto(/Geografska širina/, '');
    await typeInto(/Geografska dužina/, '');
    await submit();
    const lat = screen.getByLabelText(/Geografska širina/);
    const lon = screen.getByLabelText(/Geografska dužina/);
    await waitFor(() => {
      expect(lat).toHaveAccessibleDescription('Polje je obavezno.');
    });
    expect(lon).toHaveAccessibleDescription('Polje je obavezno.');
    expect(lat).toBeInvalid();
    expect(createTrail).not.toHaveBeenCalled();
  });

  it('refuses coordinates out of range', async () => {
    await open();
    await fillValidForm();
    await typeInto(/Geografska širina/, '91');
    await typeInto(/Geografska dužina/, '-181');
    await submit();
    expect(await screen.findByText('Od -90 do 90.')).toBeInTheDocument();
    expect(screen.getByText('Od -180 do 180.')).toBeInTheDocument();
    expect(createTrail).not.toHaveBeenCalled();
  });

  it('shows what is missing in an empty form', async () => {
    await open();
    await submit();
    expect(await screen.findByLabelText('Naziv staze')).toHaveAccessibleDescription(
      'Polje je obavezno.',
    );
    expect(screen.getByLabelText('Masiv')).toHaveAccessibleDescription('Izaberite masiv.');
    expect(screen.getByLabelText('Potrebna oprema')).toHaveAccessibleDescription(
      'Polje je obavezno.',
    );
    expect(screen.getByLabelText('Deonica 1')).toHaveAccessibleDescription('Polje je obavezno.');
    expect(createTrail).not.toHaveBeenCalled();
  });

  it('sends numbers, the sections and the ticked tags, then opens the new trail', async () => {
    const router = await open();
    await fillValidForm();
    const user = userEvent.setup();
    await user.click(screen.getByLabelText('Izvor vode'));
    await user.click(screen.getByLabelText('Markirana'));
    await user.click(screen.getByRole('button', { name: 'Dodaj deonicu' }));
    await typeInto('Deonica 2', 'Grebenom do vrha.');
    await submit();
    await waitFor(() => {
      expect(router.state.location.pathname).toBe('/trails/21');
    });
    expect(createTrail).toHaveBeenCalledWith({
      name: 'Nova staza',
      massif_id: 2,
      trail_type: 'summit',
      length_km: 12.5,
      ascent_m: 800,
      peak_elevation_m: 1500,
      peak_lat: 43.275,
      peak_lon: 20.813,
      season: 'summer',
      start_time_of_day: 'morning',
      duration_min: 300,
      difficulty: 'medium',
      group_size: 6,
      equipment: 'Vetrovka',
      sections: [{ description: 'Do sedla.' }, { description: 'Grebenom do vrha.' }],
      tags: expect.arrayContaining(['water_source', 'marked']) as string[],
    });
    expect(uploadTrailImage).not.toHaveBeenCalled();
  });

  it('keeps at least one section and removes the chosen one', async () => {
    await open();
    const user = userEvent.setup();
    expect(screen.getByRole('button', { name: 'Ukloni deonicu 1' })).toBeDisabled();
    await user.click(screen.getByRole('button', { name: 'Dodaj deonicu' }));
    await typeInto('Deonica 1', 'prva');
    await typeInto('Deonica 2', 'druga');
    await user.click(screen.getByRole('button', { name: 'Ukloni deonicu 1' }));
    expect(screen.getByLabelText('Deonica 1')).toHaveValue('druga');
    expect(screen.queryByLabelText('Deonica 2')).not.toBeInTheDocument();
  });

  it('uploads the chosen photo after the trail was created', async () => {
    const router = await open();
    await fillValidForm();
    const file = new File(['x'], 'photo.png', { type: 'image/png' });
    await userEvent.setup().upload(screen.getByLabelText(/Izaberite sliku/), file);
    await submit();
    await waitFor(() => {
      expect(router.state.location.pathname).toBe('/trails/21');
    });
    expect(uploadTrailImage).toHaveBeenCalledWith(21, file);
  });

  it('refuses a photo the server would refuse, before anything is sent', async () => {
    await open();
    await fillValidForm();
    const gif = new File(['x'], 'photo.gif', { type: 'image/gif' });
    await userEvent
      .setup({ applyAccept: false })
      .upload(screen.getByLabelText(/Izaberite sliku/), gif);
    expect(await screen.findByText(/Dozvoljene su samo JPEG, PNG i WebP/)).toBeInTheDocument();
    await submit();
    await waitFor(() => {
      expect(createTrail).not.toHaveBeenCalled();
    });
  });

  it('continues on the edit page when only the photo failed, so the trail is not created twice', async () => {
    vi.mocked(uploadTrailImage).mockRejectedValue(
      new ApiError(413, 'PAYLOAD_TOO_LARGE', 'Slika je prevelika.'),
    );
    const router = await open();
    await fillValidForm();
    await userEvent
      .setup()
      .upload(
        screen.getByLabelText(/Izaberite sliku/),
        new File(['x'], 'a.png', { type: 'image/png' }),
      );
    await submit();
    await waitFor(() => {
      expect(router.state.location.pathname).toBe('/trails/21/edit');
    });
    expect(
      await screen.findByText('Staza je sačuvana, ali slika nije izmenjena: Slika je prevelika.'),
    ).toBeInTheDocument();
    expect(createTrail).toHaveBeenCalledOnce();
  });

  it('creates the trail only once when the button is pressed twice', async () => {
    vi.mocked(createTrail).mockImplementation(
      () => new Promise((resolve) => setTimeout(() => resolve({ ...trail, id: 21 }), 50)),
    );
    await open();
    await fillValidForm();
    const button = screen.getByRole('button', { name: 'Objavi stazu' });
    const user = userEvent.setup();
    await user.dblClick(button);
    await waitFor(() => {
      expect(createTrail).toHaveBeenCalledOnce();
    });
  });

  it('shows the field errors of the server under the fields', async () => {
    vi.mocked(createTrail).mockRejectedValue(
      new ApiError(422, 'VALIDATION_ERROR', 'Neispravni podaci.', {
        name: ['Naziv je zauzet.'],
        peak_lat: ['Mora biti između -90 i 90.'],
      }),
    );
    const router = await open();
    await fillValidForm();
    await submit();
    expect(await screen.findByText('Naziv je zauzet.')).toBeInTheDocument();
    expect(screen.getByText('Mora biti između -90 i 90.')).toBeInTheDocument();
    expect(router.state.location.pathname).toBe('/trails/new');
  });

  it('shows an error that belongs to no field above the form', async () => {
    vi.mocked(createTrail).mockRejectedValue(
      new ApiError(403, 'FORBIDDEN', 'Samo autori objavljuju staze.'),
    );
    await open();
    await fillValidForm();
    await submit();
    expect(await screen.findByText('Samo autori objavljuju staze.')).toBeInTheDocument();
  });

  it('shows an error when the massifs cannot be loaded', async () => {
    vi.mocked(listMassifs).mockRejectedValueOnce(
      new ApiError(500, 'INTERNAL_ERROR', 'Greška na serveru.'),
    );
    renderAt('/trails/new', routes, { user: author });
    expect(await screen.findByText('Greška na serveru.')).toBeInTheDocument();
    await userEvent.setup().click(screen.getByRole('button', { name: 'Pokušaj ponovo' }));
    expect(await screen.findByRole('heading', { name: 'Nova staza' })).toBeInTheDocument();
  });
});

describe('edit trail form', () => {
  const open = async (user: User = author) => {
    const router = renderAt('/trails/7/edit', routes, { user });
    return router;
  };

  it('is filled with the current values', async () => {
    await open();
    expect(await screen.findByLabelText('Naziv staze')).toHaveValue('Uspon na Midžor');
    expect(screen.getByLabelText('Masiv')).toHaveValue('1');
    expect(screen.getByLabelText(/Dužina/)).toHaveValue('14.2');
    expect(screen.getByLabelText(/Geografska širina/)).toHaveValue('43.3953');
    expect(screen.getByLabelText('Težina')).toHaveValue('hard');
    expect(screen.getByLabelText('Deonica 2')).toHaveValue('Grebenom do vrha.');
    expect(screen.getByLabelText('Markirana')).toBeChecked();
    expect(screen.getByLabelText('Izvor vode')).toBeChecked();
    expect(screen.getByLabelText('Planinarski dom')).not.toBeChecked();
  });

  it('saves the whole trail and returns to its page', async () => {
    const router = await open();
    await screen.findByLabelText('Naziv staze');
    await typeInto('Naziv staze', 'Novi naziv');
    await userEvent.setup().click(screen.getByLabelText('Markirana'));
    await submit('Sačuvaj izmene');
    await waitFor(() => {
      expect(router.state.location.pathname).toBe('/trails/7');
    });
    expect(updateTrail).toHaveBeenCalledWith(
      7,
      expect.objectContaining({
        name: 'Novi naziv',
        massif_id: 1,
        peak_lat: 43.3953,
        tags: ['water_source'],
        sections: [{ description: 'Od doma do sedla.' }, { description: 'Grebenom do vrha.' }],
      }),
    );
    expect(createTrail).not.toHaveBeenCalled();
  });

  it('removes the current photo when asked', async () => {
    vi.mocked(getTrail).mockResolvedValue({ ...trail, image_url: '/api/images/9' });
    const router = await open();
    await screen.findByAltText('Trenutna fotografija staze');
    await userEvent.setup().click(screen.getByLabelText('Ukloni trenutnu sliku'));
    expect(screen.queryByAltText('Trenutna fotografija staze')).not.toBeInTheDocument();
    await submit('Sačuvaj izmene');
    await waitFor(() => {
      expect(router.state.location.pathname).toBe('/trails/7');
    });
    expect(removeTrailImage).toHaveBeenCalledWith(7);
  });

  it('stays on the form with a message when the photo cannot be changed', async () => {
    vi.mocked(uploadTrailImage).mockRejectedValue(
      new ApiError(415, 'UNSUPPORTED_MEDIA_TYPE', 'Loš format.'),
    );
    const router = await open();
    await screen.findByLabelText('Naziv staze');
    await userEvent
      .setup()
      .upload(
        screen.getByLabelText(/Izaberite sliku/),
        new File(['x'], 'a.png', { type: 'image/png' }),
      );
    await submit('Sačuvaj izmene');
    expect(
      await screen.findByText('Staza je sačuvana, ali slika nije izmenjena: Loš format.'),
    ).toBeInTheDocument();
    expect(router.state.location.pathname).toBe('/trails/7/edit');
  });

  it('refuses to edit the trail of somebody else', async () => {
    await open(otherAuthor);
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Samo autor staze može da je menja.',
    );
    expect(screen.queryByLabelText('Naziv staze')).not.toBeInTheDocument();
  });

  it('shows "not found" for a trail that does not exist', async () => {
    vi.mocked(getTrail).mockRejectedValue(new ApiError(404, 'NOT_FOUND', 'Trail not found.'));
    await open();
    expect(
      await screen.findByRole('heading', { name: 'Stranica nije pronađena' }),
    ).toBeInTheDocument();
  });

  it('shows the 403 of the server when the owner changed meanwhile', async () => {
    vi.mocked(updateTrail).mockRejectedValue(
      new ApiError(403, 'FORBIDDEN', 'Niste autor ove staze.'),
    );
    await open();
    await screen.findByLabelText('Naziv staze');
    await submit('Sačuvaj izmene');
    expect(await screen.findByText('Niste autor ove staze.')).toBeInTheDocument();
  });

  it('puts the tag boxes in one group', async () => {
    await open();
    const group = (await screen.findByText('Oznake')).closest('fieldset');
    expect(within(group as HTMLElement).getAllByRole('checkbox')).toHaveLength(5);
  });
});
