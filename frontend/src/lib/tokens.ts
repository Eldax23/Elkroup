export type Tokens = { access: string; refresh: string };

const KEY = 'elkroup.tokens';
const listeners = new Set<() => void>();

// read every time instead of being kept in a variable , because another tab can change them
export function getTokens(): Tokens | null {
  try {
    const tokens = JSON.parse(localStorage.getItem(KEY) ?? 'null');
    return typeof tokens?.access === 'string' && typeof tokens?.refresh === 'string' ? tokens : null;
  } catch {
    return null;
  }
}

export function saveTokens(tokens: Tokens) {
  localStorage.setItem(KEY, JSON.stringify(tokens));
  listeners.forEach((listener) => listener());
}

export function clearTokens() {
  localStorage.removeItem(KEY);
  listeners.forEach((listener) => listener());
}

// the refresh token stays the same until the user logs out , so it tells if the account changed
export const getSession = () => getTokens()?.refresh ?? null;

// also runs when the user logs in or out from another tab
export function onTokensChange(listener: () => void) {
  const onStorage = (event: StorageEvent) => {
    if (event.key === KEY || event.key === null) listener();
  };
  listeners.add(listener);
  window.addEventListener('storage', onStorage);
  return () => {
    listeners.delete(listener);
    window.removeEventListener('storage', onStorage);
  };
}
