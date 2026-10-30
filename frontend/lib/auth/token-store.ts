/**
 * Access-token storage.
 *
 * The token lives in a module-scoped variable only: never `localStorage`, never
 * `sessionStorage`, never a cookie written by JavaScript. A page reload loses it and the session is
 * re-established with the HttpOnly refresh cookie (`docs/SECURITY.md` §2).
 */
let accessToken: string | null = null;

export function getAccessToken(): string | null {
  return accessToken;
}

export function setAccessToken(token: string | null): void {
  accessToken = token;
}

export function clearAccessToken(): void {
  accessToken = null;
}
