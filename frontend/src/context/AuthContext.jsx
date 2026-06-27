import { createContext, useContext, useState, useEffect, useCallback } from "react";
import api, { TOKEN_KEY, apiError } from "@/lib/api";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [organization, setOrganization] = useState(null);
  const [setupRequired, setSetupRequired] = useState(null);
  const [loading, setLoading] = useState(true);

  const loadMe = useCallback(async () => {
    try {
      const { data } = await api.get("/auth/me");
      setUser(data.user);
      setOrganization(data.organization);
    } catch {
      setUser(null);
      setOrganization(null);
      localStorage.removeItem(TOKEN_KEY);
    } finally {
      setLoading(false);
    }
  }, []);

  const checkSetup = useCallback(async () => {
    try {
      const { data } = await api.get("/auth/setup-status");
      setSetupRequired(!!data.setup_required);
    } catch {
      setSetupRequired(false);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (window.location.hash?.includes("session_id=")) {
      setLoading(false);
      return;
    }
    if (!localStorage.getItem(TOKEN_KEY)) {
      checkSetup();
      return;
    }
    loadMe();
  }, [loadMe, checkSetup]);

  const persist = (data) => {
    if (data.token) localStorage.setItem(TOKEN_KEY, data.token);
    setUser(data.user);
  };

  const login = async (email, password) => {
    const { data } = await api.post("/auth/login", { email, password });
    persist(data);
    await loadMe();
    return data.user;
  };

  const register = async (payload) => {
    const { data } = await api.post("/auth/register", payload);
    persist(data);
    await loadMe();
    return data.user;
  };

  const setup = async (payload) => {
    const { data } = await api.post("/auth/setup", payload);
    persist(data);
    setSetupRequired(false);
    await loadMe();
    return data.user;
  };

  const googleSession = async (sessionId) => {
    const { data } = await api.post("/auth/google/session", { session_id: sessionId });
    persist(data);
    await loadMe();
    return data.user;
  };

  const logout = async () => {
    try { await api.post("/auth/logout"); } catch {}
    localStorage.removeItem(TOKEN_KEY);
    setUser(null);
    setOrganization(null);
  };

  const changePassword = async (currentPassword, newPassword) => {
    const { data } = await api.post("/auth/change-password", {
      current_password: currentPassword || null,
      new_password: newPassword,
    });
    return data;
  };

  const forgotPassword = async (email) => {
    const { data } = await api.post("/auth/forgot-password", { email });
    return data;
  };

  const resetPassword = async (token, newPassword) => {
    const { data } = await api.post("/auth/reset-password", { token, new_password: newPassword });
    return data;
  };

  return (
    <AuthContext.Provider value={{ user, organization, loading, setupRequired, login, register, setup, googleSession, logout, changePassword, forgotPassword, resetPassword, refresh: loadMe, setOrganization }}>
      {children}
    </AuthContext.Provider>
  );
}

export const useAuth = () => useContext(AuthContext);
export { apiError };
