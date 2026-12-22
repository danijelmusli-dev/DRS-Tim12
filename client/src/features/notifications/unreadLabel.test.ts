import { describe, expect, it } from 'vitest';
import { badgeText, bellLabel } from './unreadLabel';

describe('badgeText', () => {
  it.each([
    [null, null],
    [0, null],
    [3, '3'],
    [99, '99'],
    [100, '99+'],
  ])('%s -> %s', (count, expected) => {
    expect(badgeText(count)).toBe(expected);
  });
});

describe('bellLabel', () => {
  it.each([
    [null, 'Obaveštenja'],
    [0, 'Obaveštenja'],
    [1, 'Obaveštenja, 1 nepročitano'],
    [3, 'Obaveštenja, 3 nepročitana'],
    [5, 'Obaveštenja, 5 nepročitanih'],
    [11, 'Obaveštenja, 11 nepročitanih'],
    [21, 'Obaveštenja, 21 nepročitano'],
    [150, 'Obaveštenja, 150 nepročitanih'],
  ])('%s -> %s', (count, expected) => {
    expect(bellLabel(count)).toBe(expected);
  });
});
