import { describe, expect, it } from 'vitest';
import { formatDuration, lockedMessage } from './lockMessage';

describe('lock message', () => {
  it.each([
    [5, '5 s'],
    [60, '1 min'],
    [842, '14 min 2 s'],
    [900, '15 min'],
  ])('formats %i seconds as %s', (seconds, expected) => {
    expect(formatDuration(seconds)).toBe(expected);
  });

  it('names the time to wait, or falls back when the server did not send it', () => {
    expect(lockedMessage(842)).toContain('14 min 2 s');
    expect(lockedMessage(null)).toContain('kasnije');
  });
});
