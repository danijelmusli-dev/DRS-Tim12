const SECONDS_PER_MINUTE = 60;

/** `842` becomes "14 min 2 s". */
export function formatDuration(totalSeconds: number): string {
  const minutes = Math.floor(totalSeconds / SECONDS_PER_MINUTE);
  const seconds = totalSeconds % SECONDS_PER_MINUTE;
  if (minutes === 0) return `${seconds} s`;
  return seconds === 0 ? `${minutes} min` : `${minutes} min ${seconds} s`;
}

export function lockedMessage(retryAfterSeconds: number | null): string {
  const base = 'Nalog je privremeno blokiran zbog previše neuspelih pokušaja.';
  return retryAfterSeconds === null
    ? `${base} Pokušajte ponovo kasnije.`
    : `${base} Pokušajte ponovo za ${formatDuration(retryAfterSeconds)}.`;
}
