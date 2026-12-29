import React, { createContext, useCallback, useEffect, useState } from 'react';
import { authApi } from '../api/authApi';
import { onUnauthorized } from '../api/axiosInstance';
import { storageService } from '../services/storageService';

export const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);

  const checkSession = useCallback(async () => {
    try {
      const me = await authApi.getMe();
      setUser(me);
      return me;
    } catch {
      setUser(null);
      return null;
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    checkSession();
  }, [checkSession]);

  useEffect(() => {
    return onUnauthorized(() => {
      setUser(null);
    });
  }, []);

  const login = useCallback(async (email, password) => {
    const data = await authApi.login(email, password);
    if (data.access_token) {
      storageService.setToken(data.access_token);
    }
    const loggedInUser = data.user || (await authApi.getMe());
    setUser(loggedInUser);
    return loggedInUser;
  }, []);

  const loginWithToken = useCallback(
    async (token) => {
      storageService.setToken(token.trim());
      return checkSession();
    },
    [checkSession]
  );

  const logout = useCallback(async () => {
    try {
      await authApi.logout();
    } catch {
      // Ignore network errors during logout cleanup
    } finally {
      storageService.clearToken();
      setUser(null);
    }
  }, []);

  const value = {
    user,
    loading,
    isAuthenticated: Boolean(user),
    isAdmin: user?.role === 'admin',
    login,
    loginWithToken,
    logout,
    refreshSession: checkSession,
  };

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
