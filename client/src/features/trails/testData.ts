import type { PaginatedEnvelope } from '../../app/api/types';
import type { Massif, Trail, TrailSummary } from './types';

export const massifs: Massif[] = [
  { id: 1, name: 'Stara planina' },
  { id: 2, name: 'Kopaonik' },
];

export const trail: Trail = {
  id: 7,
  name: 'Uspon na Midžor',
  massif: massifs[0] as Massif,
  trail_type: 'summit',
  length_km: 14.2,
  ascent_m: 980,
  peak_elevation_m: 2169,
  peak_lat: 43.3953,
  peak_lon: 22.6783,
  season: 'summer',
  start_time_of_day: 'early_morning',
  duration_min: 390,
  difficulty: 'hard',
  group_size: 4,
  equipment: 'Planinarske cipele\nVetrovka',
  sections: [
    { position: 1, description: 'Od doma do sedla.' },
    { position: 2, description: 'Grebenom do vrha.' },
  ],
  tags: ['marked', 'water_source'],
  image_url: null,
  author: { id: 3, first_name: 'Jovan', last_name: 'Petrović' },
  avg_rating: 4.5,
  rating_count: 8,
  favorites_count: 12,
  my_rating: null,
  is_favorite: false,
  created_at: '2026-12-10T11:00:00Z',
  updated_at: '2026-12-10T11:00:00Z',
};

export const summary: TrailSummary = {
  id: trail.id,
  name: trail.name,
  massif: trail.massif,
  trail_type: trail.trail_type,
  length_km: trail.length_km,
  ascent_m: trail.ascent_m,
  peak_elevation_m: trail.peak_elevation_m,
  difficulty: trail.difficulty,
  duration_min: trail.duration_min,
  image_url: trail.image_url,
  author: trail.author,
  avg_rating: trail.avg_rating,
  rating_count: trail.rating_count,
  favorites_count: trail.favorites_count,
};

export function pageOf(
  data: TrailSummary[],
  meta: Partial<PaginatedEnvelope<TrailSummary>['meta']> = {},
): PaginatedEnvelope<TrailSummary> {
  return {
    data,
    meta: { page: 1, per_page: 20, total: data.length, pages: 1, ...meta },
  };
}
