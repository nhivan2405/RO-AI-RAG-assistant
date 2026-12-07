import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from 'react';
import type { Credentials, Registration, SessionResponse, User } from './model';
import { authService } from './service';

const SESSION_KEY = 'ro-ai-session';

interface AuthContextValue {
  user: User | null;
  token: string | null;
  loading: boolean;
  login: (input: Credentials) => Promise<void>;
  register: (input: Registration) => Promise<void>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

function readSession(): SessionResponse | null {
  try {
    const stored = sessionStorage.getItem(SESSION_KEY);
    if (!stored) return null;
    const session = JSON.parse(stored) as SessionResponse;
    if (
      !session.access_token ||
      Date.parse(session.expires_at) <= Date.now()
    ) {
      sessionStorage.removeItem(SESSION_KEY);
      return null;
    }
    return session;
  } catch {
    sessionStorage.removeItem(SESSION_KEY);
    return null;
  }
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<SessionResponse | null>(readSession);
  const [loading, setLoading] = useState(Boolean(session));

  const clearSession = useCallback(() => {
    sessionStorage.removeItem(SESSION_KEY);
    setSession(null);
  }, []);

  useEffect(() => {
    window.addEventListener('ro-ai-session-expired', clearSession);
    return () => window.removeEventListener('ro-ai-session-expired', clearSession);
  }, [clearSession]);

  useEffect(() => {
    if (!session) return;
    let active = true;
    authService
      .me(session.access_token)
      .then(user => {
        if (active) {
          setSession(current => (current ? { ...current, user } : null));
        }
      })
      .catch(() => {
        if (active) clearSession();
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [clearSession, session?.access_token]);

  useEffect(() => {
    if (!session) return;
    const remaining = Date.parse(session.expires_at) - Date.now();
    if (remaining <= 0) {
      clearSession();
      return;
    }
    const timer = window.setTimeout(clearSession, Math.min(remaining, 2_147_483_647));
    return () => window.clearTimeout(timer);
  }, [session?.expires_at, clearSession]);

  async function login(input: Credentials) {
    const result = await authService.login(input);
    sessionStorage.setItem(SESSION_KEY, JSON.stringify(result));
    setSession(result);
    setLoading(false);
  }

  async function register(input: Registration) {
    await authService.register(input);
    await login({ email: input.email, password: input.password });
  }

  async function logout() {
    try { if (session) await authService.logout(session.access_token); }
    finally { clearSession(); }
  }

  return (
    <AuthContext.Provider
      value={{
        user: session?.user ?? null,
        token: session?.access_token ?? null,
        loading,
        login,
        register,
        logout,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) throw new Error('AuthProvider is required');
  return context;
}
