/** Matches the user object of `docs/contracts/api/auth.md`. */
export type Role = 'hiker' | 'author' | 'admin';
export type Gender = 'male' | 'female' | 'other';

export interface User {
  id: number;
  first_name: string;
  last_name: string;
  email: string;
  birth_date: string;
  gender: Gender;
  country: string;
  street: string;
  street_number: string;
  role: Role;
  /** `null` or `/api/images/{id}`. */
  avatar_url: string | null;
  created_at: string;
}
