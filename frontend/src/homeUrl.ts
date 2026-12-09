// EarnKeep - home link guard
// The dock's ⌂ link may go to a same-site path ("/lovelace/0", not "//host")
// or an http(s) URL. Anything else (javascript:, data:, backslash tricks)
// falls back to "/". The server enforces the same rule (store.py).

const SAFE_HOME_URL = /^(?:\/(?![/\\])[^\s\\]*|https?:\/\/[^\s\\/]+[^\s\\]*)$/i;

export function isSafeHomeUrl(value: unknown): value is string {
  return typeof value === 'string' && SAFE_HOME_URL.test(value);
}

export function safeHomeUrl(value: unknown): string {
  return isSafeHomeUrl(value) ? value : '/';
}
