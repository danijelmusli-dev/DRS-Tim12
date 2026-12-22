/** Matches `docs/contracts/api/trails.md` ("Trail object", "Trail summary" and "Values"). */
export const DIFFICULTIES = ['easy', 'medium', 'hard'] as const;
export const TRAIL_TYPES = ['loop', 'one_way', 'summit', 'ridge', 'riverside'] as const;
export const SEASONS = ['spring', 'summer', 'autumn', 'winter', 'all_year'] as const;
export const START_TIMES = ['early_morning', 'morning', 'midday', 'afternoon'] as const;
export const TAGS = [
  'marked',
  'water_source',
  'mountain_hut',
  'child_friendly',
  'pets_allowed',
] as const;

export type Difficulty = (typeof DIFFICULTIES)[number];
export type TrailType = (typeof TRAIL_TYPES)[number];
export type Season = (typeof SEASONS)[number];
export type StartTime = (typeof START_TIMES)[number];
export type Tag = (typeof TAGS)[number];

export const DIFFICULTY_LABELS: Record<Difficulty, string> = {
  easy: 'Laka',
  medium: 'Srednja',
  hard: 'Zahtevna',
};

export const TRAIL_TYPE_LABELS: Record<TrailType, string> = {
  loop: 'Kružna',
  one_way: 'Jednosmerna',
  summit: 'Uspon na vrh',
  ridge: 'Grebenska',
  riverside: 'Staza uz reku',
};

export const SEASON_LABELS: Record<Season, string> = {
  spring: 'Proleće',
  summer: 'Leto',
  autumn: 'Jesen',
  winter: 'Zima',
  all_year: 'Cela godina',
};

export const START_TIME_LABELS: Record<StartTime, string> = {
  early_morning: 'Rano jutro',
  morning: 'Jutro',
  midday: 'Podne',
  afternoon: 'Posle podne',
};

export const TAG_LABELS: Record<Tag, string> = {
  marked: 'Markirana',
  water_source: 'Izvor vode',
  mountain_hut: 'Planinarski dom',
  child_friendly: 'Pogodna za decu',
  pets_allowed: 'Dozvoljeni ljubimci',
};

export interface Massif {
  id: number;
  name: string;
}

export interface TrailAuthor {
  id: number;
  first_name: string;
  last_name: string;
}

export interface TrailSummary {
  id: number;
  name: string;
  massif: Massif;
  trail_type: TrailType;
  length_km: number;
  ascent_m: number;
  peak_elevation_m: number;
  difficulty: Difficulty;
  duration_min: number;
  /** `null` or `/api/images/{id}`. */
  image_url: string | null;
  author: TrailAuthor;
  avg_rating: number | null;
  rating_count: number;
  favorites_count: number;
}

export interface Trail extends TrailSummary {
  peak_lat: number;
  peak_lon: number;
  season: Season;
  start_time_of_day: StartTime;
  group_size: number;
  equipment: string;
  sections: { position: number; description: string }[];
  tags: Tag[];
  my_rating: number | null;
  is_favorite: boolean;
  created_at: string;
  updated_at: string;
}

/** The body of `POST /api/trails` and `PUT /api/trails/{id}` ("Trail input"). */
export interface TrailInput {
  name: string;
  massif_id: number;
  trail_type: TrailType;
  length_km: number;
  ascent_m: number;
  peak_elevation_m: number;
  peak_lat: number;
  peak_lon: number;
  season: Season;
  start_time_of_day: StartTime;
  duration_min: number;
  difficulty: Difficulty;
  group_size: number;
  equipment: string;
  sections: { description: string }[];
  tags: Tag[];
}

export const SORTS = ['-created_at', 'created_at', 'name', '-name'] as const;
export type Sort = (typeof SORTS)[number];

export const SORT_LABELS: Record<Sort, string> = {
  '-created_at': 'Najnovije',
  created_at: 'Najstarije',
  name: 'Naziv (A–Ž)',
  '-name': 'Naziv (Ž–A)',
};

/** The filters of `GET /api/trails`; an empty value means "no filter". */
export interface TrailQuery {
  q: string;
  massif_id: string;
  difficulty: '' | Difficulty;
  trail_type: '' | TrailType;
  sort: Sort;
  page: number;
}

/** `45` → "45 min", `360` → "6 h", `390` → "6 h 30 min". */
export function formatDuration(minutes: number): string {
  const hours = Math.floor(minutes / 60);
  const rest = minutes % 60;
  if (hours === 0) return `${rest} min`;
  return rest === 0 ? `${hours} h` : `${hours} h ${rest} min`;
}
