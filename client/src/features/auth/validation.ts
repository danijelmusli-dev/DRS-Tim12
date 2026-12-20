import { z } from 'zod';

/** The same rules as the server (`docs/contracts/api/auth.md`, REQ-69); the server stays the authority. */
export const NAME_MAX_LENGTH = 50;
export const COUNTRY_MAX_LENGTH = 100;
export const STREET_MAX_LENGTH = 150;
export const STREET_NUMBER_MAX_LENGTH = 20;
export const PASSWORD_MIN_LENGTH = 8;
export const PASSWORD_MAX_LENGTH = 128;
export const EMAIL_MAX_LENGTH = 254;
const EMAIL_LOCAL_MAX_LENGTH = 64;
export const EARLIEST_BIRTH_DATE = '1900-01-01';

const ATOM = "[A-Za-z0-9!#$%&'*+/=?^_`{|}~-]+";
const LABEL = '[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?';
const EMAIL_PATTERN = new RegExp(`^${ATOM}(?:\\.${ATOM})*@(?:${LABEL}\\.)+[A-Za-z]{2,63}$`);
/** Control, unpaired surrogate, invisible format and line or paragraph separator characters. */
const FORBIDDEN_CHARACTERS = /[\p{Cc}\p{Cs}\p{Cf}\p{Zl}\p{Zp}]/u;
const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/;

const MESSAGES = {
  required: 'Polje je obavezno.',
  controlCharacters: 'Nisu dozvoljeni kontrolni znakovi.',
  email: 'Unesite ispravnu email adresu.',
  date: 'Unesite datum u obliku GGGG-MM-DD.',
  future: 'Datum ne može biti u budućnosti.',
  tooEarly: 'Datum ne može biti pre 1900-01-01.',
} as const;

/** Characters as the server counts them (code points), not UTF-16 units. */
function lengthOf(value: string): number {
  return [...value].length;
}

function text(maxLength: number) {
  return z
    .string()
    .trim()
    .refine((value) => lengthOf(value) >= 1, MESSAGES.required)
    .refine((value) => lengthOf(value) <= maxLength, `Najviše ${maxLength} znakova.`)
    .refine((value) => !FORBIDDEN_CHARACTERS.test(value), MESSAGES.controlCharacters);
}

const email = z
  .string()
  .trim()
  .refine((value) => value.length > 0, MESSAGES.required)
  .refine(
    (value) =>
      /^[\x20-\x7e]*$/.test(value) &&
      value.length <= EMAIL_MAX_LENGTH &&
      value.indexOf('@') <= EMAIL_LOCAL_MAX_LENGTH &&
      EMAIL_PATTERN.test(value),
    MESSAGES.email,
  )
  .transform((value) => value.toLowerCase());

const registrationPassword = z
  .string()
  .refine((value) => value.length > 0, MESSAGES.required)
  .refine(
    (value) => lengthOf(value) >= PASSWORD_MIN_LENGTH && lengthOf(value) <= PASSWORD_MAX_LENGTH,
    `Lozinka mora imati ${PASSWORD_MIN_LENGTH} do ${PASSWORD_MAX_LENGTH} znakova.`,
  )
  .refine((value) => /\p{L}/u.test(value), 'Lozinka mora sadržati bar jedno slovo.')
  .refine((value) => /\p{Nd}/u.test(value), 'Lozinka mora sadržati bar jednu cifru.')
  .refine((value) => !FORBIDDEN_CHARACTERS.test(value), MESSAGES.controlCharacters);

/** Today as `YYYY-MM-DD` in UTC, the day the server compares with. */
export function todayIso(now: Date = new Date()): string {
  return now.toISOString().slice(0, 10);
}

function isRealDate(value: string): boolean {
  if (!ISO_DATE.test(value)) return false;
  const parsed = new Date(`${value}T00:00:00Z`);
  return !Number.isNaN(parsed.getTime()) && parsed.toISOString().slice(0, 10) === value;
}

const birthDate = z
  .string()
  .refine((value) => value.length > 0, MESSAGES.required)
  .refine(isRealDate, MESSAGES.date)
  .refine((value) => !isRealDate(value) || value >= EARLIEST_BIRTH_DATE, MESSAGES.tooEarly)
  .refine((value) => !isRealDate(value) || value <= todayIso(), MESSAGES.future);

export const GENDERS = ['male', 'female', 'other'] as const;

export const registrationSchema = z.object({
  first_name: text(NAME_MAX_LENGTH),
  last_name: text(NAME_MAX_LENGTH),
  email,
  password: registrationPassword,
  birth_date: birthDate,
  gender: z.enum(GENDERS, { error: 'Izaberite pol.' }),
  country: text(COUNTRY_MAX_LENGTH),
  street: text(STREET_MAX_LENGTH),
  street_number: text(STREET_NUMBER_MAX_LENGTH),
});

/** At login only presence and the maximum length are checked; strength rules apply at registration. */
export const loginSchema = z.object({
  email,
  password: z
    .string()
    .refine((value) => value.length > 0, MESSAGES.required)
    .refine(
      (value) => lengthOf(value) <= PASSWORD_MAX_LENGTH,
      `Najviše ${PASSWORD_MAX_LENGTH} znakova.`,
    ),
});

export type RegistrationInput = z.input<typeof registrationSchema>;
export type RegistrationData = z.output<typeof registrationSchema>;
export type LoginInput = z.input<typeof loginSchema>;
export type LoginData = z.output<typeof loginSchema>;

/** Single-field rules, reused by the profile form so both screens validate alike. */
export {
  text as textRule,
  email as emailRule,
  birthDate as birthDateRule,
  registrationPassword as newPasswordRule,
};
