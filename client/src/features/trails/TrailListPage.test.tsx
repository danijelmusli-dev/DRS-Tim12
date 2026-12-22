import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '../../app/api/errors';
import { hiker, renderAt } from '../auth/testUtils';
import type { User } from '../auth/types';
import { TrailListPage } from './TrailListPage';
import { parseQuery } from './helpers';
import { massifs, pageOf, summary } from './testData';
import { listMassifs, listTrails } from './trailsApi';

vi.mock('./trailsApi', async (importOriginal) => ({
  ...(await importOriginal<typeof import('./trailsApi')>()),
  listTrails: vi.fn(),
  listMassifs: vi.fn(),
}));

const author: User = { ...hiker, id: 3, role: 'author' };
const routes = [{ path: '/', element: <TrailListPage /> }];
const second = { ...summary, id: 8, name: 'Jelak', difficulty: 'easy' as const, avg_rating: null };

function open(path = '/', user: User = hiker) {
  return renderAt(path, routes, { user });
}

const lastQuery = () => vi.mocked(listTrails).mock.lastCall?.[0];

beforeEach(() => {
  vi.mocked(listTrails)
    .mockReset()
    .mockResolvedValue(pageOf([summary, second]));
  vi.mocked(listMassifs).mockReset().mockResolvedValue(massifs);
});

describe('TrailListPage', () => {
  it('lists the trails with their key facts', async () => {
    open();
    const link = await screen.findByRole('link', { name: 'Uspon na Midžor' });
    const card = link.closest('article');
    expect(card).toHaveTextContent('Stara planina');
    expect(card).toHaveTextContent('Uspon na vrh');
    expect(card).toHaveTextContent('Zahtevna');
    expect(card).toHaveTextContent('14.2 km');
    expect(card).toHaveTextContent('6 h 30 min');
    expect(card).toHaveTextContent('4.50 (8)');
    expect(card).toHaveTextContent('Jovan Petrović');
    expect(link).toHaveAttribute('href', '/trails/7');
    expect(screen.getByText(/Još nema ocena/)).toBeInTheDocument();
    expect(screen.getByText('Pronađeno staza: 2')).toBeInTheDocument();
  });

  it('asks for the first page, newest first, without filters', async () => {
    open();
    await screen.findByText('Jelak');
    expect(lastQuery()).toEqual({
      q: '',
      massif_id: '',
      difficulty: '',
      trail_type: '',
      sort: '-created_at',
      page: 1,
    });
  });

  it('offers "Nova staza" to authors only', async () => {
    open('/', author);
    expect(await screen.findByRole('link', { name: 'Nova staza' })).toHaveAttribute(
      'href',
      '/trails/new',
    );
  });

  it('does not offer "Nova staza" to hikers', async () => {
    open();
    await screen.findByText('Jelak');
    expect(screen.queryByRole('link', { name: 'Nova staza' })).not.toBeInTheDocument();
  });

  it('shows the massifs in the filter', async () => {
    open();
    const select = await screen.findByLabelText('Masiv');
    await waitFor(() => {
      expect(within(select).getByRole('option', { name: 'Kopaonik' })).toBeInTheDocument();
    });
  });

  it('filters by difficulty and goes back to the first page', async () => {
    const router = open('/?page=3');
    await screen.findByText('Jelak');
    await userEvent.setup().selectOptions(screen.getByLabelText('Težina'), 'hard');
    await waitFor(() => {
      expect(lastQuery()).toMatchObject({ difficulty: 'hard', page: 1 });
    });
    expect(router.state.location.search).toBe('?difficulty=hard');
  });

  it('filters by massif, type and sort order', async () => {
    const router = open();
    const user = userEvent.setup();
    await screen.findByText('Jelak');
    await waitFor(() => {
      expect(within(screen.getByLabelText('Masiv')).getAllByRole('option')).toHaveLength(3);
    });
    await user.selectOptions(screen.getByLabelText('Masiv'), 'Kopaonik');
    await user.selectOptions(screen.getByLabelText('Tip staze'), 'ridge');
    await user.selectOptions(screen.getByLabelText('Redosled'), 'name');
    await waitFor(() => {
      expect(lastQuery()).toMatchObject({ massif_id: '2', trail_type: 'ridge', sort: 'name' });
    });
    expect(router.state.location.search).toBe('?massif_id=2&trail_type=ridge&sort=name');
  });

  it('searches by name when the search form is submitted', async () => {
    const router = open();
    const user = userEvent.setup();
    await screen.findByText('Jelak');
    await user.type(screen.getByLabelText('Pretraga po nazivu'), '  100% midžor ');
    await user.click(screen.getByRole('button', { name: 'Pretraži' }));
    await waitFor(() => {
      expect(lastQuery()).toMatchObject({ q: '100% midžor', page: 1 });
    });
    expect(router.state.location.search).toBe('?q=100%25+mid%C5%BEor');
  });

  it('reads the filters from the address and drops values the server would refuse', async () => {
    open('/?q=jelak&massif_id=2&difficulty=hard&trail_type=cliff&sort=id&page=abc');
    await screen.findByText('Jelak');
    expect(lastQuery()).toEqual({
      q: 'jelak',
      massif_id: '2',
      difficulty: 'hard',
      trail_type: '',
      sort: '-created_at',
      page: 1,
    });
    expect(screen.getByLabelText('Pretraga po nazivu')).toHaveValue('jelak');
    expect(screen.getByLabelText('Težina')).toHaveValue('hard');
  });

  it.each(['0', '-2', '1.5', '100001', 'x'])('treats page=%s as the first page', async (page) => {
    open(`/?page=${page}`);
    await screen.findByText('Jelak');
    expect(lastQuery()?.page).toBe(1);
  });

  it('moves between pages', async () => {
    vi.mocked(listTrails).mockResolvedValue(pageOf([summary], { total: 45, pages: 3 }));
    const router = open();
    const user = userEvent.setup();
    await screen.findByText('Strana 1 od 3');
    await user.click(screen.getByRole('button', { name: 'Sledeća' }));
    await waitFor(() => {
      expect(lastQuery()?.page).toBe(2);
    });
    expect(router.state.location.search).toBe('?page=2');
  });

  it('says so when nothing matches', async () => {
    vi.mocked(listTrails).mockResolvedValue(pageOf([]));
    open();
    expect(await screen.findByText('Nema staza za izabrane filtere.')).toBeInTheDocument();
    expect(screen.queryByRole('article')).not.toBeInTheDocument();
  });

  it('shows the server error and tries again on request', async () => {
    vi.mocked(listTrails).mockRejectedValueOnce(
      new ApiError(500, 'INTERNAL_ERROR', 'Greška na serveru.'),
    );
    open();
    expect(await screen.findByText('Greška na serveru.')).toBeInTheDocument();
    await userEvent.setup().click(screen.getByRole('button', { name: 'Pokušaj ponovo' }));
    expect(await screen.findByText('Jelak')).toBeInTheDocument();
    expect(listTrails).toHaveBeenCalledTimes(2);
  });

  it('shows a spinner while the trails load', () => {
    vi.mocked(listTrails).mockReturnValue(new Promise(() => undefined));
    open();
    expect(screen.getByRole('status')).toHaveTextContent('Učitavanje');
  });

  it('applies the typed text together with another filter, so the box matches the list', async () => {
    const router = open();
    const user = userEvent.setup();
    await screen.findByText('Jelak');
    await user.type(screen.getByLabelText('Pretraga po nazivu'), 'midzor');
    await user.selectOptions(screen.getByLabelText('Težina'), 'hard');
    await waitFor(() => {
      expect(lastQuery()).toMatchObject({ q: 'midzor', difficulty: 'hard' });
    });
    expect(screen.getByLabelText('Pretraga po nazivu')).toHaveValue('midzor');
    expect(router.state.location.search).toBe('?q=midzor&difficulty=hard');
  });

  it('keeps the search box (and its focus) when a search is submitted', async () => {
    open();
    const user = userEvent.setup();
    await screen.findByText('Jelak');
    const box = screen.getByLabelText('Pretraga po nazivu');
    await user.type(box, 'jelak{Enter}');
    await waitFor(() => {
      expect(lastQuery()?.q).toBe('jelak');
    });
    expect(screen.getByLabelText('Pretraga po nazivu')).toBe(box);
    expect(box).toHaveFocus();
  });

  it('follows the address when it changes, for instance with the back button', async () => {
    const router = open('/?q=jelak');
    await screen.findByText('Jelak');
    expect(screen.getByLabelText('Pretraga po nazivu')).toHaveValue('jelak');
    await router.navigate('/?q=midzor');
    await waitFor(() => {
      expect(screen.getByLabelText('Pretraga po nazivu')).toHaveValue('midzor');
    });
  });
});

describe('parseQuery', () => {
  it.each([
    ['massif_id=2147483648', 'massif_id', ''],
    ['massif_id=9999999999', 'massif_id', ''],
    ['massif_id=2147483647', 'massif_id', '2147483647'],
    ['massif_id=0', 'massif_id', ''],
    [`q=${'a'.repeat(151)}`, 'q', ''],
    [`q=${'a'.repeat(150)}`, 'q', 'a'.repeat(150)],
    ['q=a%00b', 'q', ''],
    ['q=a%0Ab', 'q', ''],
    ['q=%20%20jelak%20', 'q', 'jelak'],
  ])('reads %s', (search, field, expected) => {
    expect(parseQuery(new URLSearchParams(search))[field as 'q' | 'massif_id']).toBe(expected);
  });
});
