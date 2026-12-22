import type { InternalAxiosRequestConfig } from 'axios';
import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import { apiClient } from '../../app/api';
import { clearToken, setToken } from '../auth/tokenStorage';
import { massifs, pageOf, summary, trail } from './testData';
import {
  createTrail,
  deleteTrail,
  getTrail,
  imageSrc,
  listMassifs,
  listTrails,
  queryParams,
  removeTrailImage,
  updateTrail,
  uploadTrailImage,
} from './trailsApi';
import type { TrailInput, TrailQuery } from './types';

const originalAdapter = apiClient.defaults.adapter;
let sent: InternalAxiosRequestConfig[];

function reply(data: unknown, status = 200) {
  apiClient.defaults.adapter = (config) => {
    sent.push(config);
    return Promise.resolve({ status, statusText: '', data, headers: {}, config });
  };
}

beforeEach(() => {
  sent = [];
  setToken('current-token');
});

afterEach(() => {
  apiClient.defaults.adapter = originalAdapter;
  clearToken();
});

const noFilters: TrailQuery = {
  q: '',
  massif_id: '',
  difficulty: '',
  trail_type: '',
  sort: '-created_at',
  page: 1,
};

const input: TrailInput = {
  name: trail.name,
  massif_id: 1,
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
  equipment: 'x',
  sections: [{ description: 'y' }],
  tags: [],
};

describe('queryParams', () => {
  it('sends only the sort and the page when nothing is filtered', () => {
    expect(queryParams(noFilters)).toEqual({ sort: '-created_at', page: 1 });
  });

  it('sends the filters that are set, with the search text trimmed', () => {
    expect(
      queryParams({
        q: '  midžor ',
        massif_id: '3',
        difficulty: 'hard',
        trail_type: 'ridge',
        sort: 'name',
        page: 2,
      }),
    ).toEqual({
      q: 'midžor',
      massif_id: '3',
      difficulty: 'hard',
      trail_type: 'ridge',
      sort: 'name',
      page: 2,
    });
  });

  it('does not send a blank search', () => {
    expect(queryParams({ ...noFilters, q: '   ' })).not.toHaveProperty('q');
  });
});

describe('trails API', () => {
  it('lists a page of trails', async () => {
    reply(pageOf([summary]));
    const result = await listTrails({ ...noFilters, difficulty: 'hard' });
    expect(result.data).toHaveLength(1);
    expect(sent[0]).toMatchObject({
      method: 'get',
      url: '/trails',
      params: { sort: '-created_at', page: 1, difficulty: 'hard' },
    });
  });

  it('reads one trail and the massifs', async () => {
    reply({ data: trail });
    expect(await getTrail(7)).toEqual(trail);
    expect(sent[0]).toMatchObject({ method: 'get', url: '/trails/7' });
    reply({ data: massifs });
    expect(await listMassifs()).toEqual(massifs);
    expect(sent[1]).toMatchObject({ method: 'get', url: '/massifs' });
  });

  it('creates, updates and deletes a trail', async () => {
    reply({ data: trail }, 201);
    expect(await createTrail(input)).toEqual(trail);
    expect(sent[0]).toMatchObject({ method: 'post', url: '/trails' });
    expect(JSON.parse(sent[0]?.data as string)).toEqual(input);

    reply({ data: trail });
    await updateTrail(7, input);
    expect(sent[1]).toMatchObject({ method: 'put', url: '/trails/7' });

    reply(undefined, 204);
    await deleteTrail(7);
    expect(sent[2]).toMatchObject({ method: 'delete', url: '/trails/7' });
  });

  it('uploads the image in the "image" field and removes it', async () => {
    reply({ data: { image_url: '/api/images/9' } });
    const file = new File(['x'], 'photo.png', { type: 'image/png' });
    expect(await uploadTrailImage(7, file)).toBe('/api/images/9');
    expect(sent[0]).toMatchObject({ method: 'put', url: '/trails/7/image' });
    expect((sent[0]?.data as FormData).get('image')).toBe(file);

    reply(undefined, 204);
    await removeTrailImage(7);
    expect(sent[1]).toMatchObject({ method: 'delete', url: '/trails/7/image' });
  });

  it('builds the image address on the API host', () => {
    expect(imageSrc('/api/images/9')).toMatch(/^https?:\/\/[^/]+\/api\/images\/9$/);
  });
});
