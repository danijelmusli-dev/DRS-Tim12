import { apiClient } from '../../app/api';
import type { Envelope, PaginatedEnvelope } from '../../app/api/types';
import { getRuntimeConfig } from '../../app/config';
import type { Massif, Trail, TrailInput, TrailQuery, TrailSummary } from './types';

const TRAILS_PATH = '/trails';
const IMAGE_FIELD = 'image';

/** Only the filters that are set are sent; the server's defaults apply to the rest. */
export function queryParams(query: TrailQuery): Record<string, string | number> {
  const params: Record<string, string | number> = { sort: query.sort, page: query.page };
  const q = query.q.trim();
  if (q) params.q = q;
  if (query.massif_id) params.massif_id = query.massif_id;
  if (query.difficulty) params.difficulty = query.difficulty;
  if (query.trail_type) params.trail_type = query.trail_type;
  return params;
}

export async function listTrails(
  query: TrailQuery,
  signal?: AbortSignal,
): Promise<PaginatedEnvelope<TrailSummary>> {
  const response = await apiClient.get<PaginatedEnvelope<TrailSummary>>(TRAILS_PATH, {
    params: queryParams(query),
    signal,
  });
  return response.data;
}

export async function getTrail(id: number, signal?: AbortSignal): Promise<Trail> {
  const response = await apiClient.get<Envelope<Trail>>(`${TRAILS_PATH}/${id}`, { signal });
  return response.data.data;
}

export async function listMassifs(signal?: AbortSignal): Promise<Massif[]> {
  const response = await apiClient.get<Envelope<Massif[]>>('/massifs', { signal });
  return response.data.data;
}

export async function createTrail(input: TrailInput): Promise<Trail> {
  const response = await apiClient.post<Envelope<Trail>>(TRAILS_PATH, input);
  return response.data.data;
}

export async function updateTrail(id: number, input: TrailInput): Promise<Trail> {
  const response = await apiClient.put<Envelope<Trail>>(`${TRAILS_PATH}/${id}`, input);
  return response.data.data;
}

export async function deleteTrail(id: number): Promise<void> {
  await apiClient.delete(`${TRAILS_PATH}/${id}`);
}

export async function uploadTrailImage(id: number, file: File): Promise<string> {
  const body = new FormData();
  body.append(IMAGE_FIELD, file);
  const response = await apiClient.put<Envelope<{ image_url: string }>>(
    `${TRAILS_PATH}/${id}/image`,
    body,
  );
  return response.data.data.image_url;
}

export async function removeTrailImage(id: number): Promise<void> {
  await apiClient.delete(`${TRAILS_PATH}/${id}/image`);
}

/** `image_url` is a path on the API host (`/api/images/{id}`), not on the page's host. */
export function imageSrc(imageUrl: string): string {
  const apiBase = new URL(getRuntimeConfig().API_URL, window.location.href);
  return new URL(imageUrl, apiBase).toString();
}
