import { afterEach, expect, it } from 'vitest';
import { DEFAULT_CONFIG, getRuntimeConfig } from './config';

const original = window.__CONFIG__;
afterEach(() => {
  window.__CONFIG__ = original;
});

it('returns the values from config.js', () => {
  expect(getRuntimeConfig().API_URL).toBe('http://api.test/api');
});

it('falls back to the local defaults when config.js did not load', () => {
  delete window.__CONFIG__;
  expect(getRuntimeConfig()).toEqual(DEFAULT_CONFIG);
});
