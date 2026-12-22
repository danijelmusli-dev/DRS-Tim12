import type { InternalAxiosRequestConfig } from 'axios';
import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import { apiClient } from '../../app/api';
import { clearToken, setToken } from '../auth/tokenStorage';
import {
  PAGE_SIZE,
  fetchNotifications,
  fetchUnreadCount,
  markAllNotificationsRead,
  markNotificationRead,
} from './notificationsApi';
import { makeItem } from './testUtils';

const originalAdapter = apiClient.defaults.adapter;
let sent: InternalAxiosRequestConfig[];

function reply(data: unknown) {
  apiClient.defaults.adapter = (config) => {
    sent.push(config);
    return Promise.resolve({ status: 200, statusText: '', data, headers: {}, config });
  };
}

beforeEach(() => {
  sent = [];
  setToken('token');
});
afterEach(() => {
  apiClient.defaults.adapter = originalAdapter;
  clearToken();
});

describe('notificationsApi', () => {
  it('lists with page, page size and the unread filter, and returns the unread count of the meta', async () => {
    reply({
      data: [makeItem(1)],
      meta: { page: 2, per_page: PAGE_SIZE, total: 11, pages: 2, unread_count: 4 },
    });
    const result = await fetchNotifications({ page: 2, unreadOnly: true });
    expect(sent[0]?.method).toBe('get');
    expect(sent[0]?.url).toBe('/notifications');
    expect(sent[0]?.params).toEqual({ page: 2, per_page: PAGE_SIZE, unread_only: true });
    expect(result.items).toHaveLength(1);
    expect(result.unreadCount).toBe(4);
    expect(result.meta.pages).toBe(2);
  });

  it('drops list items without an id or a text message', async () => {
    reply({
      data: [makeItem(1), { id: 2, message: { html: true } }, null, { message: 'no id' }],
      meta: { page: 1, per_page: PAGE_SIZE, total: 4, pages: 1, unread_count: 1 },
    });
    expect(
      (await fetchNotifications({ page: 1, unreadOnly: false })).items.map((item) => item.id),
    ).toEqual([1]);
  });

  it('rejects a list that is not a list', async () => {
    reply({ data: 'oops', meta: {} });
    await expect(fetchNotifications({ page: 1, unreadOnly: false })).rejects.toMatchObject({
      code: 'UNKNOWN',
    });
  });

  it('reads the counter', async () => {
    reply({ data: { unread_count: 7 } });
    expect(await fetchUnreadCount()).toBe(7);
    expect(sent[0]?.method).toBe('get');
    expect(sent[0]?.url).toBe('/notifications/unread-count');
  });

  it('marks one notification read with PATCH and returns the new count', async () => {
    reply({ data: makeItem(9, { is_read: true }), meta: { unread_count: 2 } });
    const result = await markNotificationRead(9);
    expect(sent[0]?.method).toBe('patch');
    expect(sent[0]?.url).toBe('/notifications/9/read');
    expect(result.notification.is_read).toBe(true);
    expect(result.unreadCount).toBe(2);
  });

  it('marks all read with PATCH', async () => {
    reply({ data: { updated: 3, unread_count: 0 } });
    expect(await markAllNotificationsRead()).toEqual({ updated: 3, unreadCount: 0 });
    expect(sent[0]?.method).toBe('patch');
    expect(sent[0]?.url).toBe('/notifications/read-all');
  });
});
