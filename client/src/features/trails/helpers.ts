import { DIFFICULTIES, SORTS, TRAIL_TYPES, type Sort, type TrailQuery } from './types';

export const NEW_TRAIL_PATH = '/trails/new';
export const DEFAULT_SORT: Sort = '-created_at';

export function oneOf<T extends string>(value: string | null, allowed: readonly T[]): T | '' {
  return allowed.find((candidate) => candidate === value) ?? '';
}

/** The filters in the address bar, with every unknown value dropped (the server would answer 422). */
export function parseQuery(params: URLSearchParams): TrailQuery {
  const page = Number(params.get('page'));
  const massif = params.get('massif_id') ?? '';
  return {
    q: params.get('q') ?? '',
    massif_id: /^[1-9]\d{0,9}$/.test(massif) ? massif : '',
    difficulty: oneOf(params.get('difficulty'), DIFFICULTIES),
    trail_type: oneOf(params.get('trail_type'), TRAIL_TYPES),
    sort: oneOf(params.get('sort'), SORTS) || DEFAULT_SORT,
    page: Number.isInteger(page) && page >= 1 && page <= 100_000 ? page : 1,
  };
}

export function editPath(id: number): string {
  return `/trails/${id}/edit`;
}

export function ratingText(average: number | null, count: number): string {
  return average === null ? 'Još nema ocena' : `${average.toFixed(2)} (${count})`;
}
