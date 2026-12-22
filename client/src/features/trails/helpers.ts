import { DIFFICULTIES, SORTS, TRAIL_TYPES, type Sort, type TrailQuery } from './types';

export const NEW_TRAIL_PATH = '/trails/new';
export const DEFAULT_SORT: Sort = '-created_at';

const MAX_MASSIF_ID = 2 ** 31 - 1; // ids are 32-bit INTEGER columns on the server
const MAX_SEARCH_LENGTH = 150;
const FORBIDDEN_IN_SEARCH = /[\p{Cc}\p{Cs}\p{Cf}\p{Zl}\p{Zp}]/u;

export function oneOf<T extends string>(value: string | null, allowed: readonly T[]): T | '' {
  return allowed.find((candidate) => candidate === value) ?? '';
}

/** The filters in the address bar, with every unknown value dropped (the server would answer 422). */
export function parseQuery(params: URLSearchParams): TrailQuery {
  const page = Number(params.get('page'));
  const massif = params.get('massif_id') ?? '';
  const q = (params.get('q') ?? '').trim();
  const validMassif = /^[1-9]\d{0,9}$/.test(massif) && Number(massif) <= MAX_MASSIF_ID;
  return {
    q: [...q].length <= MAX_SEARCH_LENGTH && !FORBIDDEN_IN_SEARCH.test(q) ? q : '',
    massif_id: validMassif ? massif : '',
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
