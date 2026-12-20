import { describe, expect, it } from 'vitest';
import { hiker } from '../auth/testUtils';
import { AVATAR_MAX_BYTES, avatarProblem, createProfileSchema } from './validation';

const schema = createProfileSchema(hiker.email);
const valid = {
  first_name: 'Marko',
  last_name: 'Marković',
  email: 'marko@example.com',
  birth_date: '1994-05-17',
  gender: 'male',
  country: 'Srbija',
  street: 'Knez Mihailova',
  street_number: '12a',
  new_password: '',
  current_password: '',
};

function messages(input: unknown): Record<string, string> {
  const result = schema.safeParse(input);
  if (result.success) return {};
  return Object.fromEntries(
    result.error.issues.map((issue) => [String(issue.path[0]), issue.message]),
  );
}

describe('createProfileSchema', () => {
  it('accepts unchanged data without any password', () => {
    expect(schema.safeParse(valid).success).toBe(true);
  });

  it('lowercases the email and trims names', () => {
    const result = schema.parse({ ...valid, first_name: '  Ana ', email: 'Marko@Example.com' });
    expect(result.first_name).toBe('Ana');
    expect(result.email).toBe('marko@example.com');
  });

  it('does not ask for the current password when only the email case changes', () => {
    expect(schema.safeParse({ ...valid, email: 'MARKO@example.com' }).success).toBe(true);
  });

  it('asks for the current password when the email changes', () => {
    expect(messages({ ...valid, email: 'novi@example.com' }).current_password).toMatch(
      /trenutnu lozinku/,
    );
    expect(
      schema.safeParse({ ...valid, email: 'novi@example.com', current_password: 'x' }).success,
    ).toBe(true);
  });

  it('asks for the current password when a new one is set', () => {
    expect(messages({ ...valid, new_password: 'novaLozinka9' }).current_password).toMatch(
      /trenutnu lozinku/,
    );
  });

  it('applies the registration strength rules to the new password', () => {
    const weak = messages({ ...valid, new_password: 'kratka', current_password: 'x' });
    expect(weak.new_password).toMatch(/8 do 128/);
    expect(
      messages({ ...valid, new_password: 'samoslova', current_password: 'x' }).new_password,
    ).toMatch(/cifru/);
  });

  it('rejects an empty required field and a bad gender', () => {
    expect(messages({ ...valid, country: '  ' }).country).toBe('Polje je obavezno.');
    expect(messages({ ...valid, gender: 'x' }).gender).toBe('Izaberite pol.');
  });
});

describe('avatarProblem', () => {
  it.each(['image/jpeg', 'image/png', 'image/webp'])('accepts %s', (type) => {
    expect(avatarProblem({ type, size: 1000 })).toBeNull();
  });

  it('accepts exactly 5 MB', () => {
    expect(avatarProblem({ type: 'image/png', size: AVATAR_MAX_BYTES })).toBeNull();
  });

  it('rejects other types and oversized files', () => {
    expect(avatarProblem({ type: 'image/gif', size: 10 })).toMatch(/JPEG, PNG i WebP/);
    expect(avatarProblem({ type: 'image/png', size: AVATAR_MAX_BYTES + 1 })).toMatch(/5 MB/);
  });
});
