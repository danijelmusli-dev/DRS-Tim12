import { describe, expect, it } from 'vitest';
import { trail } from './testData';
import {
  EMPTY_FORM,
  imageProblem,
  toFormValues,
  trailSchema,
  type TrailFormInput,
} from './validation';

const valid: TrailFormInput = { ...toFormValues(trail), massif_id: '1' };

function problems(changes: Partial<TrailFormInput>): Record<string, string> {
  const result = trailSchema.safeParse({ ...valid, ...changes });
  if (result.success) return {};
  return Object.fromEntries(
    result.error.issues.map((issue) => [issue.path.join('.'), issue.message]),
  );
}

describe('trailSchema', () => {
  it('turns the text fields into numbers', () => {
    const result = trailSchema.parse({ ...valid, length_km: '14,25', peak_lat: ' -43.5 ' });
    expect(result).toMatchObject({
      massif_id: 1,
      length_km: 14.25,
      peak_lat: -43.5,
      peak_lon: 22.6783,
      ascent_m: 980,
      sections: [{ description: 'Od doma do sedla.' }, { description: 'Grebenom do vrha.' }],
      tags: ['marked', 'water_source'],
    });
  });

  it('rejects an empty form field by field', () => {
    const result = trailSchema.safeParse(EMPTY_FORM);
    expect(result.success).toBe(false);
    const fields = new Set(result.error?.issues.map((issue) => issue.path[0]));
    expect(fields).toEqual(
      new Set([
        'name',
        'massif_id',
        'length_km',
        'ascent_m',
        'peak_elevation_m',
        'peak_lat',
        'peak_lon',
        'duration_min',
        'group_size',
        'equipment',
        'sections',
      ]),
    );
  });

  it.each(['peak_lat', 'peak_lon'] as const)('refuses empty and blank %s (REQ-24)', (field) => {
    expect(problems({ [field]: '' })[field]).toBe('Polje je obavezno.');
    expect(problems({ [field]: '   ' })[field]).toBe('Polje je obavezno.');
  });

  it.each([
    ['peak_lat', '90.5', 'Od -90 do 90.'],
    ['peak_lat', '-91', 'Od -90 do 90.'],
    ['peak_lon', '180.1', 'Od -180 do 180.'],
    ['peak_lat', 'abc', 'Unesite broj.'],
    ['peak_lat', '4,3,2', 'Unesite broj.'],
    ['length_km', '0', 'Više od 0 do 1000.'],
    ['length_km', '1000.01', 'Više od 0 do 1000.'],
    ['length_km', '1001', 'Više od 0 do 1000.'],
    ['length_km', '1.234', 'Najviše 2 decimale.'],
    ['ascent_m', '1.5', 'Unesite ceo broj.'],
    ['ascent_m', '20001', 'Od 0 do 20000.'],
    ['peak_elevation_m', '-1', 'Od 0 do 9000.'],
    ['duration_min', '0', 'Od 1 do 43200.'],
    ['group_size', '101', 'Od 1 do 100.'],
    ['name', 'ab', 'Najmanje 3 znaka.'],
    ['name', 'a\u0000bc', 'Nisu dozvoljeni kontrolni znakovi.'],
    ['name', 'x'.repeat(151), 'Najviše 150 znakova.'],
    ['equipment', 'x'.repeat(2001), 'Najviše 2000 znakova.'],
    ['massif_id', '', 'Izaberite masiv.'],
  ])('refuses %s = %j', (field, value, message) => {
    expect(problems({ [field]: value })[field]).toBe(message);
  });

  it.each([
    ['peak_lat', '90'],
    ['peak_lat', '-90'],
    ['peak_lon', '-180'],
    ['peak_lat', '43.39531234'],
    ['length_km', '1000'],
    ['length_km', '0.01'],
    ['ascent_m', '0'],
    ['duration_min', '43200'],
    ['group_size', '1'],
    ['name', 'abc'],
    ['length_km', '1.100'],
    ['length_km', '5.'],
    ['length_km', '.5'],
    ['peak_lat', '.5'],
    ['peak_lat', '-.25'],
  ])('accepts %s = %j', (field, value) => {
    expect(problems({ [field]: value })).toEqual({});
  });

  it('needs at least one section and no empty one', () => {
    expect(problems({ sections: [] }).sections).toBe('Dodajte bar jednu deonicu.');
    expect(problems({ sections: [{ description: '  ' }] })['sections.0.description']).toBe(
      'Polje je obavezno.',
    );
  });

  it('allows line breaks in the equipment and the sections but not other control characters', () => {
    expect(problems({ equipment: 'a\nb\tc' })).toEqual({});
    expect(problems({ equipment: 'a\u0007b' }).equipment).toBe(
      'Nisu dozvoljeni kontrolni znakovi.',
    );
    expect(problems({ sections: [{ description: 'a\nb' }] })).toEqual({});
  });

  it('shows a stored number without an exponent, so the edit form accepts it again', () => {
    const tiny = toFormValues({ ...trail, peak_lat: 1e-7, peak_lon: -2.5e-9 });
    expect(tiny.peak_lat).toBe('0.0000001');
    expect(tiny.peak_lon).toBe('-0.0000000025');
    expect(trailSchema.safeParse({ ...valid, ...tiny }).success).toBe(true);
  });

  it('refuses an unknown choice', () => {
    expect(problems({ difficulty: 'extreme' as never }).difficulty).toBe('Izaberite vrednost.');
    expect(problems({ tags: ['lava' as never] })['tags.0']).toBeDefined();
  });
});

describe('imageProblem', () => {
  it('accepts the types and the size the server accepts', () => {
    expect(imageProblem({ type: 'image/png', size: 5 * 1024 * 1024 })).toBeNull();
  });

  it('refuses other types and files over 5 MB', () => {
    expect(imageProblem({ type: 'image/gif', size: 10 })).toMatch(/JPEG, PNG i WebP/);
    expect(imageProblem({ type: 'image/png', size: 5 * 1024 * 1024 + 1 })).toMatch(/5 MB/);
  });
});
