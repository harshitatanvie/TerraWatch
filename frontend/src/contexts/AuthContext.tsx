import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import { api, REFRESH_KEY, TOKEN_KEY } from '../services/api';
import { User } from '../types';

interface AuthContextValue {
  user: User | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<User>;
  logout: () => Promise<void>;
  refreshProfile: () => Promise<void>;
  canEdit: boolean;
  isAdmin: boolean;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  const refreshProfile = useCallback(async () => {
    const token = localStorage.getItem(TOKEN_KEY);
    if (!token) {
      setUser(null);
      setLoading(false);
      return;
    }
    try {
      const resp = await api.get<User>('/auth/me');
      setUser(resp.data);
    } catch {
      localStorage.removeItem(TOKEN_KEY);
      localStorage.removeItem(REFRESH_KEY);
      setUser(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refreshProfile();
    const onLogout = () => setUser(null);
    window.addEventListener('tw:logout', onLogout);
    return () => window.removeEventListener('tw:logout', onLogout);
  }, [refreshProfile]);

  const login = async (email: string, password: string): Promise<User> => {
    const resp = await api.post('/auth/login', { email, password });
    localStorage.setItem(TOKEN_KEY, resp.data.access_token);
    localStorage.setItem(REFRESH_KEY, resp.data.refresh_token);
    setUser(resp.data.user);
    return resp.data.user;
  };

  const logout = async () => {
    const refreshToken = localStorage.getItem(REFRESH_KEY);
    try {
      await api.post('/auth/logout', refreshToken ? { refresh_token: refreshToken } : undefined);
    } catch {
      // ignore network error on logout
    }
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(REFRESH_KEY);
    setUser(null);
  };

  const canEdit = user?.role === 'ADMIN' || user?.role === 'LAND_OFFICER';
  const isAdmin = user?.role === 'ADMIN';

  return (
    <AuthContext.Provider value={{ user, loading, login, logout, refreshProfile, canEdit, isAdmin }}>
      {children}
    </AuthContext.Provider>
  );
};

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider');
  return ctx;
}
