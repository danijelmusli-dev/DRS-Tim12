import { apiClient } from '../../app/api';
import type { Envelope } from '../../app/api/types';
import { getRuntimeConfig } from '../../app/config';
import type { User } from '../auth/types';
import type { ProfileData } from './validation';

const ME_PATH = '/users/me';
const AVATAR_PATH = `${ME_PATH}/avatar`;
const AVATAR_FIELD = 'image';

/** The fields of `PATCH /api/users/me`; only changed ones are sent. */
export interface ProfileChanges {
  first_name?: string;
  last_name?: string;
  email?: string;
  birth_date?: string;
  gender?: User['gender'];
  country?: string;
  street?: string;
  street_number?: string;
  /** The new password. */
  password?: string;
  current_password?: string;
}

const PLAIN_FIELDS = [
  'first_name',
  'last_name',
  'email',
  'birth_date',
  'gender',
  'country',
  'street',
  'street_number',
] as const;

/** The request body: what differs from the stored profile, plus the passwords when they are needed. */
export function buildChanges(user: User, data: ProfileData): ProfileChanges {
  const changes: ProfileChanges = {};
  for (const field of PLAIN_FIELDS) {
    if (data[field] !== user[field]) Object.assign(changes, { [field]: data[field] });
  }
  if (data.new_password !== '') changes.password = data.new_password;
  if (changes.email !== undefined || changes.password !== undefined) {
    changes.current_password = data.current_password;
  }
  return changes;
}

export async function updateProfile(changes: ProfileChanges): Promise<User> {
  const response = await apiClient.patch<Envelope<{ user: User }>>(ME_PATH, changes);
  return response.data.data.user;
}

export async function uploadAvatar(file: File): Promise<User> {
  const body = new FormData();
  body.append(AVATAR_FIELD, file);
  const response = await apiClient.put<Envelope<{ user: User }>>(AVATAR_PATH, body);
  return response.data.data.user;
}

export async function removeAvatar(): Promise<void> {
  await apiClient.delete(AVATAR_PATH);
}

/** `avatar_url` is a path on the API host (`/api/images/{id}`), not on the page's host. */
export function avatarSrc(avatarUrl: string): string {
  const apiBase = new URL(getRuntimeConfig().API_URL, window.location.href);
  return new URL(avatarUrl, apiBase).toString();
}
