import { afterEach, expect, it } from 'vitest';
import { getRuntimeConfig } from './config';

const original = window.__CONFIG__;
afterEach(() => {
  window.__CONFIG__ = original;
});

it('returns the values from config.js', () => {
  expect(getRuntimeConfig().API_URL).toBe('http://api.test/api');
});

it('fails loudly when config.js did not load', () => {
  delete window.__CONFIG__;
  expect(() => getRuntimeConfig()).toThrow(/config\.js/);
});
