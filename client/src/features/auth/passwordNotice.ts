/**
 * "Your password was changed" notice for the login page. The profile page sets it before it ends the session; it
 * lives in sessionStorage because the route guard redirects to the login page on its own and would drop any
 * navigation state. Removed after the next successful login.
 */
const NOTICE_KEY = 'drs.password_changed';

export function markPasswordChanged(): void {
  sessionStorage.setItem(NOTICE_KEY, '1');
}

export function wasPasswordChanged(): boolean {
  return sessionStorage.getItem(NOTICE_KEY) !== null;
}

export function clearPasswordChanged(): void {
  sessionStorage.removeItem(NOTICE_KEY);
}
