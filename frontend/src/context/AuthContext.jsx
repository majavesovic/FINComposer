import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { authApi } from "../api/index.js";
import { getToken, setToken, setUnauthorizedHandler } from "../api/client.js";

const AuthContext = createContext(null);
const USER_KEY = "fin_user";

function readUser() {
  try {
    return JSON.parse(localStorage.getItem(USER_KEY) || "null");
  } catch {
    return null;
  }
}

export function AuthProvider({ children }) {
  const [token, setTok] = useState(getToken());
  const [user, setUser] = useState(readUser());
  const [sessionExpired, setSessionExpired] = useState(false);

  const clear = useCallback(() => {
    setToken(null);
    localStorage.removeItem(USER_KEY);
    setTok(null);
    setUser(null);
  }, []);

  useEffect(() => {
    setUnauthorizedHandler(() => {
      clear();
      setSessionExpired(true);
    });
    return () => setUnauthorizedHandler(null);
  }, [clear]);

  const saveUser = useCallback((u) => {
    localStorage.setItem(USER_KEY, JSON.stringify(u));
    setUser(u);
  }, []);

  const login = useCallback(
    async (username, password) => {
      const data = await authApi.login(username, password);
      setToken(data.access_token);
      setTok(data.access_token);
      saveUser(data.user);
      setSessionExpired(false);
      return data.user;
    },
    [saveUser]
  );

  const register = useCallback(async (form) => authApi.register(form), []);

  const logout = useCallback(async () => {
    try {
      await authApi.logout();
    } catch {
      /* sesija je mozda već istekla - lokalno se svakako odjavljujemo */
    }
    clear();
  }, [clear]);

  const refreshUser = useCallback(async () => {
    const me = await authApi.me();
    saveUser(me);
    return me;
  }, [saveUser]);

  const value = useMemo(
    () => ({
      token,
      user,
      isAuthenticated: Boolean(token),
      isAdmin: user?.role === "admin",
      sessionExpired,
      login,
      register,
      logout,
      refreshUser,
      setUser: saveUser,
    }),
    [token, user, sessionExpired, login, register, logout, refreshUser, saveUser]
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth mora biti unutar AuthProvider-a");
  return ctx;
}
