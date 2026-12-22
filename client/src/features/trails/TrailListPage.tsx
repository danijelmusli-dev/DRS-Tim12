import { useCallback, useMemo, useState } from 'react';
import { Link, useSearchParams } from 'react-router';
import { ErrorMessage, Pagination, Spinner } from '../../shared/components';
import { useAuth } from '../auth/useAuth';
import { TrailCard } from './TrailCard';
import { DEFAULT_SORT, NEW_TRAIL_PATH, oneOf, parseQuery } from './helpers';
import { listMassifs, listTrails } from './trailsApi';
import {
  DIFFICULTIES,
  DIFFICULTY_LABELS,
  SORTS,
  SORT_LABELS,
  TRAIL_TYPES,
  TRAIL_TYPE_LABELS,
  type TrailQuery,
} from './types';
import { errorMessage, useLoad } from './useLoad';
import './trails.css';

/** Browse and search trails (REQ-23). The filters live in the address bar, so a page can be shared. */
export function TrailListPage() {
  const { user } = useAuth();
  const [params, setParams] = useSearchParams();
  const query = useMemo(() => parseQuery(params), [params]);
  const queryKey = JSON.stringify(query);
  // The text in the search box; it follows the address when that changes (back button) and is applied
  // together with any other filter the user changes, so the box never shows text the list is not using.
  const [draft, setDraft] = useState(query.q);
  const [shownQ, setShownQ] = useState(query.q);
  if (shownQ !== query.q) {
    setShownQ(query.q);
    setDraft(query.q);
  }

  const loadTrails = useCallback((signal: AbortSignal) => listTrails(query, signal), [query]);
  const trails = useLoad(`trails:${queryKey}`, loadTrails);
  const massifs = useLoad('massifs', listMassifs);

  const change = (changes: Partial<TrailQuery>) => {
    const next = { ...query, q: draft, ...changes };
    const search = new URLSearchParams();
    if (next.q.trim()) search.set('q', next.q.trim());
    if (next.massif_id) search.set('massif_id', next.massif_id);
    if (next.difficulty) search.set('difficulty', next.difficulty);
    if (next.trail_type) search.set('trail_type', next.trail_type);
    if (next.sort !== DEFAULT_SORT) search.set('sort', next.sort);
    if (next.page > 1) search.set('page', String(next.page));
    setParams(search);
  };

  const page = trails.data;
  return (
    <section>
      <header className="trail-list-header">
        <h1>Staze</h1>
        {user?.role === 'author' && <Link to={NEW_TRAIL_PATH}>Nova staza</Link>}
      </header>
      <form
        className="trail-filters"
        role="search"
        onSubmit={(event) => {
          event.preventDefault();
          change({ page: 1 });
        }}
      >
        <label>
          Pretraga po nazivu
          <input
            type="search"
            name="q"
            value={draft}
            maxLength={150}
            onChange={(event) => {
              setDraft(event.target.value);
            }}
          />
        </label>
        <button type="submit">Pretraži</button>
        <label>
          Masiv
          <select
            value={query.massif_id}
            onChange={(event) => {
              change({ massif_id: event.target.value, page: 1 });
            }}
          >
            <option value="">Svi</option>
            {(massifs.data ?? []).map((massif) => (
              <option key={massif.id} value={String(massif.id)}>
                {massif.name}
              </option>
            ))}
          </select>
        </label>
        <label>
          Težina
          <select
            value={query.difficulty}
            onChange={(event) => {
              change({ difficulty: oneOf(event.target.value, DIFFICULTIES), page: 1 });
            }}
          >
            <option value="">Sve</option>
            {DIFFICULTIES.map((value) => (
              <option key={value} value={value}>
                {DIFFICULTY_LABELS[value]}
              </option>
            ))}
          </select>
        </label>
        <label>
          Tip staze
          <select
            value={query.trail_type}
            onChange={(event) => {
              change({ trail_type: oneOf(event.target.value, TRAIL_TYPES), page: 1 });
            }}
          >
            <option value="">Svi</option>
            {TRAIL_TYPES.map((value) => (
              <option key={value} value={value}>
                {TRAIL_TYPE_LABELS[value]}
              </option>
            ))}
          </select>
        </label>
        <label>
          Redosled
          <select
            value={query.sort}
            onChange={(event) => {
              change({ sort: oneOf(event.target.value, SORTS) || DEFAULT_SORT, page: 1 });
            }}
          >
            {SORTS.map((value) => (
              <option key={value} value={value}>
                {SORT_LABELS[value]}
              </option>
            ))}
          </select>
        </label>
      </form>

      {trails.isLoading && <Spinner />}
      {!trails.isLoading && trails.error !== undefined && (
        <ErrorMessage message={errorMessage(trails.error)} onRetry={trails.reload} />
      )}
      {page && (
        <>
          <p role="status">
            {page.meta.total === 0
              ? 'Nema staza za izabrane filtere.'
              : `Pronađeno staza: ${page.meta.total}`}
          </p>
          <ul className="trail-list">
            {page.data.map((trail) => (
              <li key={trail.id}>
                <TrailCard trail={trail} />
              </li>
            ))}
          </ul>
          <Pagination
            page={page.meta.page}
            pages={page.meta.pages}
            onPageChange={(next) => {
              change({ page: next });
            }}
          />
        </>
      )}
    </section>
  );
}
