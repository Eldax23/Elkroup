export type Tokens = { access: string; refresh: string };

const KEY = 'elkroup.tokens';
const listeners = new Set<() => void>();
// only used if the browser doesn't let us save , so the user stays logged in until he closes the page
let unsaved: Tokens | null = null;

// read every time instead of being kept in a variable , because another tab can change them
export function getTokens(): Tokens | null {
  if (unsaved) return unsaved;
  try {
    const tokens = JSON.parse(localStorage.getItem(KEY) ?? 'null');
    return typeof tokens?.access === 'string' && typeof tokens?.refresh === 'string' ? tokens : null;
  } catch {
    return null;
  }
}

export function saveTokens(tokens: Tokens) {
  try {
    localStorage.setItem(KEY, JSON.stringify(tokens));
    unsaved = null;
  } catch {
    unsaved = tokens;
  }
  listeners.forEach((listener) => listener());
}

export function clearTokens() {
  unsaved = null;
  try {
    localStorage.removeItem(KEY);
  } catch {
    // nothing was saved
  }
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
