import { z } from 'zod';
import {
  COUNTRY_MAX_LENGTH,
  GENDERS,
  NAME_MAX_LENGTH,
  PASSWORD_MAX_LENGTH,
  STREET_MAX_LENGTH,
  STREET_NUMBER_MAX_LENGTH,
  birthDateRule,
  emailRule,
  newPasswordRule,
  textRule,
} from '../auth/validation';

/** Same limits as the server (`docs/contracts/api/users.md`, REQ-69, REQ-20). */
export const AVATAR_MAX_BYTES = 5 * 1024 * 1024;
export const AVATAR_TYPES = ['image/jpeg', 'image/png', 'image/webp'] as const;

const MESSAGES = {
  currentRequired: 'Unesite trenutnu lozinku da biste promenili email ili lozinku.',
  avatarType: 'Dozvoljene su samo JPEG, PNG i WebP slike.',
  avatarSize: 'Slika može imati najviše 5 MB.',
} as const;

/** An empty field means "keep the current password"; anything else follows the registration rules. */
const optionalNewPassword = z.string().superRefine((value, context) => {
  if (value === '') return;
  const result = newPasswordRule.safeParse(value);
  if (!result.success) {
    context.addIssue({ code: 'custom', message: result.error.issues[0]?.message ?? '' });
  }
});

const currentPassword = z
  .string()
  .refine(
    (value) => [...value].length <= PASSWORD_MAX_LENGTH,
    `Najviše ${PASSWORD_MAX_LENGTH} znakova.`,
  );

/** `currentEmail` is the stored address: changing it, like a new password, needs the current password. */
export function createProfileSchema(currentEmail: string) {
  return z
    .object({
      first_name: textRule(NAME_MAX_LENGTH),
      last_name: textRule(NAME_MAX_LENGTH),
      email: emailRule,
      birth_date: birthDateRule,
      gender: z.enum(GENDERS, { error: 'Izaberite pol.' }),
      country: textRule(COUNTRY_MAX_LENGTH),
      street: textRule(STREET_MAX_LENGTH),
      street_number: textRule(STREET_NUMBER_MAX_LENGTH),
      new_password: optionalNewPassword,
      current_password: currentPassword,
    })
    .superRefine((data, context) => {
      const needsCurrent = data.email !== currentEmail.toLowerCase() || data.new_password !== '';
      if (needsCurrent && data.current_password === '') {
        context.addIssue({
          code: 'custom',
          path: ['current_password'],
          message: MESSAGES.currentRequired,
        });
      }
    });
}

export type ProfileInput = z.input<ReturnType<typeof createProfileSchema>>;
export type ProfileData = z.output<ReturnType<typeof createProfileSchema>>;

/** Returns an error message for a file the server would reject, or null. */
export function avatarProblem(file: Pick<File, 'type' | 'size'>): string | null {
  if (!(AVATAR_TYPES as readonly string[]).includes(file.type)) return MESSAGES.avatarType;
  if (file.size > AVATAR_MAX_BYTES) return MESSAGES.avatarSize;
  return null;
}
