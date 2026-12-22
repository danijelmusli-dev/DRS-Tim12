export const MAX_BADGE = 99;

/** "99+" above 99, nothing for 0 or an unknown count. */
export function badgeText(count: number | null): string | null {
  if (count === null || count <= 0) return null;
  return count > MAX_BADGE ? `${MAX_BADGE}+` : String(count);
}

/** Serbian plural of "nepročitano": 1 nepročitano, 2-4 nepročitana, 0 and 5+ nepročitanih. */
function unreadWord(count: number): string {
  const lastTwo = count % 100;
  const last = count % 10;
  if (last === 1 && lastTwo !== 11) return 'nepročitano';
  if (last >= 2 && last <= 4 && (lastTwo < 12 || lastTwo > 14)) return 'nepročitana';
  return 'nepročitanih';
}

/** Accessible name of the bell, with the real number even when the badge shows "99+". */
export function bellLabel(count: number | null): string {
  if (count === null || count <= 0) return 'Obaveštenja';
  return `Obaveštenja, ${count} ${unreadWord(count)}`;
}
