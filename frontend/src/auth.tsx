import axios from 'axios';
import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';

export type AuthUser = {
  id: string;
  username: string;
  display_name: string;
  role: string;
  status: string;
  last_login_at?: string | null;
};

type AuthContextValue = {
  user: AuthUser | null;
  checking: boolean;
  login: (username: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  refresh: () => Promise<void>;
};

const http = axios.create({ baseURL: '/api', timeout: 20000 });

const AuthContext = createContext<AuthContextValue | null>(null);

export const ROLE_LABEL: Record<string, string> = {
  ADMIN: '管理员',
  OPERATOR: '运营',
  REVIEWER: '审核',
};

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [checking, setChecking] = useState(true);

  const refresh = async () => {
    try {
      const { data } = await http.get('/auth/me');
      setUser(data.user);
    } catch {
      setUser(null);
    } finally {
      setChecking(false);
    }
  };

  useEffect(() => {
    void refresh();
  }, []);

  // 任何接口返回 401 都由 api 客户端派发该事件，这里统一切回登录态
  useEffect(() => {
    const handle = () => setUser(null);
    window.addEventListener('yf:unauthorized', handle);
    return () => window.removeEventListener('yf:unauthorized', handle);
  }, []);

  const value = useMemo<AuthContextValue>(
    () => ({
      user,
      checking,
      refresh,
      login: async (username: string, password: string) => {
        const { data } = await http.post('/auth/login', { username, password });
        setUser(data.user);
      },
      logout: async () => {
        try {
          await http.post('/auth/logout');
        } finally {
          setUser(null);
        }
      },
    }),
    [user, checking],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) throw new Error('useAuth 必须在 AuthProvider 内使用');
  return context;
}
