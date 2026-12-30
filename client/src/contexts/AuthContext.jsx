import { createContext, useContext, useEffect, useState } from "react";
import {
  apiService,
  clearAuthTokens,
  getCsrfToken,
  refreshAccessToken,
  registerUnauthorizedHandler,
  setAuthTokens,
} from "../services/api";

const AuthContext = createContext(null);
export const useAuth = () => useContext(AuthContext);

export function AuthProvider({ children }) {
  const [currentUser, setUser] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    registerUnauthorizedHandler(() => {
      clearAuthTokens();
      setUser(null);
      setError("Please sign in again.");
    });
    return () => registerUnauthorizedHandler(null);
  }, []);

  useEffect(() => {
    let active = true;
    // Only attempt silent refresh when a CSRF cookie from an existing session is present.
    if (!getCsrfToken()) {
      setLoading(false);
      return;
    }
    refreshAccessToken()
      .then((data) => {
        if (active) setUser(data.user);
      })
      .catch(() => {
        if (active) {
          clearAuthTokens();
          setUser(null);
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  async function authenticate(requestFn) {
    try {
      const { data } = await requestFn();
      setAuthTokens(data.access_token || data.token, data.csrf_token);
      setUser(data.user);
      setError("");
      return { success: true, data };
    } catch (err) {
      const message =
        err.response?.data?.error ||
        err.response?.data?.detail ||
        "Could not reach HALO.";
      setError(message);
      return { success: false, error: message };
    }
  }

  async function signOut() {
    try {
      await apiService.auth.logout();
    } catch {
      setError("Session could not be revoked on server.");
    }
    clearAuthTokens();
    setUser(null);
    return { success: true };
  }

  return (
    <AuthContext.Provider
      value={{
        currentUser,
        userProfile: {
          name: currentUser?.displayName || currentUser?.full_name,
          role: currentUser?.role,
        },
        loading,
        error,
        signOut,
        signIn: (email, password) =>
          authenticate(() => apiService.auth.login({ email, password })),
        signUp: (email, password, profile) =>
          authenticate(() =>
            apiService.auth.register({ ...profile, email, password }),
          ),
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}
