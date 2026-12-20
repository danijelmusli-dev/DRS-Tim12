import type { InternalAxiosRequestConfig } from 'axios';
import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import { apiClient } from '../../app/api';
import { hiker } from '../auth/testUtils';
import { clearToken, setToken } from '../auth/tokenStorage';
import { avatarSrc, buildChanges, removeAvatar, updateProfile, uploadAvatar } from './profileApi';
import type { ProfileData } from './validation';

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

const unchanged: ProfileData = {
  first_name: hiker.first_name,
  last_name: hiker.last_name,
  email: hiker.email,
  birth_date: hiker.birth_date,
  gender: hiker.gender,
  country: hiker.country,
  street: hiker.street,
  street_number: hiker.street_number,
  new_password: '',
  current_password: '',
};

describe('buildChanges', () => {
  it('is empty when nothing differs', () => {
    expect(buildChanges(hiker, unchanged)).toEqual({});
  });

  it('contains only the changed plain fields and no password', () => {
    const changes = buildChanges(hiker, {
      ...unchanged,
      country: 'Hrvatska',
      current_password: 'x',
    });
    expect(changes).toEqual({ country: 'Hrvatska' });
  });

  it('adds the current password when the email changes', () => {
    const changes = buildChanges(hiker, {
      ...unchanged,
      email: 'novi@example.com',
      current_password: 'lozinka123',
    });
    expect(changes).toEqual({ email: 'novi@example.com', current_password: 'lozinka123' });
  });

  it('sends the new password as `password` with the current one', () => {
    const changes = buildChanges(hiker, {
      ...unchanged,
      new_password: 'novaLozinka9',
      current_password: 'lozinka123',
    });
    expect(changes).toEqual({ password: 'novaLozinka9', current_password: 'lozinka123' });
  });
});

describe('profile requests', () => {
  it('PATCHes /users/me with the token and returns the user', async () => {
    reply({ data: { user: hiker } });
    const user = await updateProfile({ country: 'Hrvatska' });
    expect(user).toEqual(hiker);
    expect(sent[0]?.method).toBe('patch');
    expect(sent[0]?.url).toBe('/users/me');
    expect(sent[0]?.headers.Authorization).toBe('Bearer current-token');
    expect(JSON.parse(sent[0]?.data as string)).toEqual({ country: 'Hrvatska' });
  });

  it('PUTs the picture as multipart field `image`', async () => {
    reply({ data: { user: { ...hiker, avatar_url: '/api/images/9' } } });
    const file = new File(['png-bytes'], 'me.png', { type: 'image/png' });
    const user = await uploadAvatar(file);
    expect(user.avatar_url).toBe('/api/images/9');
    expect(sent[0]?.method).toBe('put');
    expect(sent[0]?.url).toBe('/users/me/avatar');
    const body = sent[0]?.data as FormData;
    expect(body).toBeInstanceOf(FormData);
    expect((body.get('image') as File).name).toBe('me.png');
  });

  it('DELETEs the picture', async () => {
    reply(undefined, 204);
    await removeAvatar();
    expect(sent[0]?.method).toBe('delete');
    expect(sent[0]?.url).toBe('/users/me/avatar');
  });
});

describe('avatarSrc', () => {
  it('resolves the image path against the API host', () => {
    expect(avatarSrc('/api/images/9')).toBe('http://api.test/api/images/9');
  });
});
