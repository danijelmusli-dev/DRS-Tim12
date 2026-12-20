import { describe, expect, it } from 'vitest';
import { loginSchema, registrationSchema } from './validation';

const valid = {
  first_name: ' Marko ',
  last_name: 'Marković',
  email: ' Marko@Example.COM ',
  password: 'lozinka123',
  birth_date: '1994-05-17',
  gender: 'male',
  country: 'Srbija',
  street: 'Knez Mihailova',
  street_number: '12a',
};

function failedFields(input: object): string[] {
  const result = registrationSchema.safeParse(input);
  return result.success
    ? []
    : [...new Set(result.error.issues.map((issue) => String(issue.path[0])))];
}

describe('registrationSchema', () => {
  it('accepts valid data, trims text and lower-cases the email', () => {
    const result = registrationSchema.parse(valid);
    expect(result.first_name).toBe('Marko');
    expect(result.email).toBe('marko@example.com');
  });

  it.each([
    '',
    'marko',
    'marko@',
    'marko@example',
    'ma..rko@example.com',
    '.m@example.com',
    'm@example.c0m',
    'mářko@example.com',
  ])('rejects the email %j', (email) => {
    expect(failedFields({ ...valid, email })).toEqual(['email']);
  });

  it.each([
    ['short', 'abc123'],
    ['no digit', 'lozinkalozinka'],
    ['no letter', '12345678'],
    ['too long', 'a1'.repeat(65)],
    ['control character', 'lozinka1\u0007'],
  ])('rejects a password: %s', (_name, password) => {
    expect(failedFields({ ...valid, password })).toEqual(['password']);
  });

  it.each(['1994-5-17', '19940517', '1994-02-30', '1899-12-31', '2999-01-01', ''])(
    'rejects the birth date %j',
    (birth_date) => {
      expect(failedFields({ ...valid, birth_date })).toEqual(['birth_date']);
    },
  );

  it('accepts the earliest birth date and today', () => {
    expect(failedFields({ ...valid, birth_date: '1900-01-01' })).toEqual([]);
    expect(failedFields({ ...valid, birth_date: new Date().toISOString().slice(0, 10) })).toEqual(
      [],
    );
  });

  it('rejects empty, too long and invisible-character text', () => {
    expect(failedFields({ ...valid, first_name: '   ' })).toEqual(['first_name']);
    expect(failedFields({ ...valid, last_name: 'a'.repeat(51) })).toEqual(['last_name']);
    expect(failedFields({ ...valid, country: 'Sr\u200Bbija' })).toEqual(['country']);
    expect(failedFields({ ...valid, street_number: '1'.repeat(21) })).toEqual(['street_number']);
  });

  it('counts characters like the server (code points)', () => {
    expect(failedFields({ ...valid, first_name: '😀'.repeat(50) })).toEqual([]);
  });

  it('rejects an unknown gender', () => {
    expect(failedFields({ ...valid, gender: 'x' })).toEqual(['gender']);
  });
});

describe('loginSchema', () => {
  it('needs a valid email and any non-empty password', () => {
    expect(loginSchema.safeParse({ email: 'a@b.rs', password: 'x' }).success).toBe(true);
    expect(loginSchema.safeParse({ email: 'nope', password: 'x' }).success).toBe(false);
    expect(loginSchema.safeParse({ email: 'a@b.rs', password: '' }).success).toBe(false);
    expect(loginSchema.safeParse({ email: 'a@b.rs', password: 'x'.repeat(129) }).success).toBe(
      false,
    );
  });
});
