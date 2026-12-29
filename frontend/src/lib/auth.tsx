import { createContext, use, useCallback, useEffect, useState, useSyncExternalStore, type ReactNode } from 'react';
import { api, ApiError } from './api';
import { clearTokens, getSession, getTokens, onTokensChange, saveTokens, type Tokens } from './tokens';

export type User = {
  id: number;
  username: string;
  email: string;
  email_verified: boolean;
  bio: string;
  profile_pic: string | null;
  created_at: string;
  followers_count: number;
  following_count: number;
};

type Auth = {
  // loading until the account of the saved token is known
  status: 'loading' | 'in' | 'out' | 'error';
  user: User | null;
  login: (email: string, password: string) => Promise<void>;
  register: (account: { username: string; email: string; password: string }) => Promise<void>;
  logout: () => Promise<void>;
  reload: () => Promise<void>;
};

const AuthContext = createContext<Auth | null>(null);

export function useAuth() {
  const auth = use(AuthContext);
  if (!auth) throw new Error('useAuth only works inside AuthProvider');
  return auth;
}

// the account and the session that it belongs to , so the account of an old session is never shown
type Loaded = { session: string; user: User | null };

export function AuthProvider({ children }: { children: ReactNode }) {
  const session = useSyncExternalStore(onTokensChange, getSession);
  const [loaded, setLoaded] = useState<Loaded | null>(null);

  const reload = useCallback(async () => {
    const current = getSession();
    if (!current) return;
    try {
      const user = await api<User>('/users/myprofile/');
      setLoaded({ session: current, user });
    } catch (error) {
      if (!(error instanceof ApiError)) throw error;
      // if the session ended , the tokens are already gone and the user is logged out
      // an account that already loaded stays , the server is probably down for a moment
      setLoaded((old) => (old?.session === current && old.user ? old : { session: current, user: null }));
    }
  }, []);

  const known = loaded?.session === session ? loaded : null;
  const missing = session !== null && known === null;
  useEffect(() => {
    if (missing) void reload();
  }, [missing, session, reload]);

  function start(tokens: Tokens, user: User | null) {
    if (user) setLoaded({ session: tokens.refresh, user });
    saveTokens(tokens);
  }

  const auth: Auth = {
    status: session === null ? 'out' : known === null ? 'loading' : known.user ? 'in' : 'error',
    user: session === null ? null : (known?.user ?? null),
    async login(email, password) {
      start(await api<Tokens>('/auth/login/', { method: 'POST', body: { email, password }, anonymous: true }), null);
    },
    async register(account) {
      const { user, tokens } = await api<{ user: User; tokens: Tokens }>(
        '/auth/register/', { method: 'POST', body: account, anonymous: true },
      );
      start(tokens, user);
    },
    async logout() {
      const tokens = getTokens();
      // logged out here first , so a slow connection doesn't keep the user waiting
      clearTokens();
      // then the token is blocked in the backend too
      if (tokens) await api('/auth/logout/', { method: 'POST', body: { refresh: tokens.refresh }, session: tokens }).catch(() => {});
    },
    reload,
  };

  return <AuthContext value={auth}>{children}</AuthContext>;
}
