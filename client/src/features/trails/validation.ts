import { z } from 'zod';
import {
  DIFFICULTIES,
  SEASONS,
  START_TIMES,
  TAGS,
  TRAIL_TYPES,
  type Trail,
  type TrailInput,
} from './types';

/** The same rules as the server (`docs/contracts/api/trails.md`, "Trail input"); the server stays the authority. */
export const NAME_MIN_LENGTH = 3;
export const NAME_MAX_LENGTH = 150;
export const EQUIPMENT_MAX_LENGTH = 2000;
export const SECTION_MAX_LENGTH = 2000;
export const MAX_SECTIONS = 50;
export const IMAGE_MAX_BYTES = 5 * 1024 * 1024;
export const IMAGE_TYPES = ['image/jpeg', 'image/png', 'image/webp'] as const;

const MESSAGES = {
  required: 'Polje je obavezno.',
  number: 'Unesite broj.',
  integer: 'Unesite ceo broj.',
  controlCharacters: 'Nisu dozvoljeni kontrolni znakovi.',
  sections: 'Dodajte bar jednu deonicu.',
  imageType: 'Dozvoljene su samo JPEG, PNG i WebP slike.',
  imageSize: 'Slika može imati najviše 5 MB.',
} as const;

/** Control characters except line breaks and tabs (equipment and sections are multi-line). */
const SINGLE_LINE_FORBIDDEN = /[\p{Cc}\p{Cs}\p{Cf}\p{Zl}\p{Zp}]/u;
const MULTI_LINE_FORBIDDEN = /[^\P{Cc}\n\t]|[\p{Cs}\p{Cf}\p{Zl}\p{Zp}]/u;
const NUMBER_PATTERN = /^[+-]?(?:\d+(?:[.,]\d*)?|[.,]\d+)$/;

function lengthOf(value: string): number {
  return [...value].length;
}

function text(minLength: number, maxLength: number, multiline = false) {
  const forbidden = multiline ? MULTI_LINE_FORBIDDEN : SINGLE_LINE_FORBIDDEN;
  return z
    .string()
    .trim()
    .refine((value) => lengthOf(value) >= 1, MESSAGES.required)
    .refine(
      (value) => lengthOf(value) === 0 || lengthOf(value) >= minLength,
      `Najmanje ${minLength} znaka.`,
    )
    .refine((value) => lengthOf(value) <= maxLength, `Najviše ${maxLength} znakova.`)
    .refine((value) => !forbidden.test(value), MESSAGES.controlCharacters);
}

interface NumberRule {
  min: number;
  max: number;
  integer?: boolean;
  /** At most this many digits after the decimal point; no limit when missing. */
  decimals?: number;
  /** Smallest allowed value is excluded (length must be above 0). */
  exclusiveMin?: boolean;
}

/** A form field holds text; an empty field is an error, never `0` or `NaN`. */
function numberField({ min, max, integer = false, decimals, exclusiveMin = false }: NumberRule) {
  const range = `${exclusiveMin ? 'Više od' : 'Od'} ${min} do ${max}.`;
  return z
    .string()
    .trim()
    .refine((value) => value !== '', MESSAGES.required)
    .refine((value) => value === '' || NUMBER_PATTERN.test(value), MESSAGES.number)
    .refine(
      (value) => !NUMBER_PATTERN.test(value) || !integer || /^[+-]?\d+$/.test(value),
      MESSAGES.integer,
    )
    .refine(
      (value) =>
        decimals === undefined ||
        !NUMBER_PATTERN.test(value) ||
        (value.split(/[.,]/)[1] ?? '').replace(/0+$/, '').length <= decimals,
      `Najviše ${decimals ?? 0} decimale.`,
    )
    .transform((value) => Number(value.replace(',', '.')))
    .refine((value) => Number.isNaN(value) || (exclusiveMin ? value > min : value >= min), range)
    .refine((value) => Number.isNaN(value) || value <= max, range);
}

const choice = <T extends readonly [string, ...string[]]>(values: T) =>
  z.enum(values, { error: 'Izaberite vrednost.' });

export const trailSchema = z.object({
  name: text(NAME_MIN_LENGTH, NAME_MAX_LENGTH),
  massif_id: z
    .string()
    .refine((value) => value !== '', 'Izaberite masiv.')
    .transform(Number),
  trail_type: choice(TRAIL_TYPES),
  length_km: numberField({ min: 0, max: 1000, decimals: 2, exclusiveMin: true }),
  ascent_m: numberField({ min: 0, max: 20_000, integer: true }),
  peak_elevation_m: numberField({ min: 0, max: 9_000, integer: true }),
  peak_lat: numberField({ min: -90, max: 90 }),
  peak_lon: numberField({ min: -180, max: 180 }),
  season: choice(SEASONS),
  start_time_of_day: choice(START_TIMES),
  duration_min: numberField({ min: 1, max: 43_200, integer: true }),
  difficulty: choice(DIFFICULTIES),
  group_size: numberField({ min: 1, max: 100, integer: true }),
  equipment: text(1, EQUIPMENT_MAX_LENGTH, true),
  sections: z
    .array(z.object({ description: text(1, SECTION_MAX_LENGTH, true) }))
    .min(1, MESSAGES.sections)
    .max(MAX_SECTIONS, `Najviše ${MAX_SECTIONS} deonica.`),
  tags: z.array(z.enum(TAGS)),
});

/** What the fields hold while the user types (all text). */
export type TrailFormInput = z.input<typeof trailSchema>;
/** The validated values, numbers included; this is the request body. */
export type TrailFormData = z.output<typeof trailSchema> & TrailInput;

export const EMPTY_FORM: TrailFormInput = {
  name: '',
  massif_id: '',
  trail_type: 'summit',
  length_km: '',
  ascent_m: '',
  peak_elevation_m: '',
  peak_lat: '',
  peak_lon: '',
  season: 'summer',
  start_time_of_day: 'morning',
  duration_min: '',
  difficulty: 'medium',
  group_size: '',
  equipment: '',
  sections: [{ description: '' }],
  tags: [],
};

/** `String(n)` without the exponent form (`1e-7`), which the number fields would refuse. */
function plain(value: number): string {
  return /e/i.test(String(value)) ? value.toFixed(12).replace(/\.?0+$/, '') : String(value);
}

export function toFormValues(trail: Trail): TrailFormInput {
  return {
    name: trail.name,
    massif_id: String(trail.massif.id),
    trail_type: trail.trail_type,
    length_km: plain(trail.length_km),
    ascent_m: String(trail.ascent_m),
    peak_elevation_m: String(trail.peak_elevation_m),
    peak_lat: plain(trail.peak_lat),
    peak_lon: plain(trail.peak_lon),
    season: trail.season,
    start_time_of_day: trail.start_time_of_day,
    duration_min: String(trail.duration_min),
    difficulty: trail.difficulty,
    group_size: String(trail.group_size),
    equipment: trail.equipment,
    sections: trail.sections.map(({ description }) => ({ description })),
    tags: [...trail.tags],
  };
}

/** Returns an error message for a file the server would reject, or null. */
export function imageProblem(file: Pick<File, 'type' | 'size'>): string | null {
  if (!(IMAGE_TYPES as readonly string[]).includes(file.type)) return MESSAGES.imageType;
  if (file.size > IMAGE_MAX_BYTES) return MESSAGES.imageSize;
  return null;
}
