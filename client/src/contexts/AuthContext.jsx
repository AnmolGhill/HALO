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
      const code = err.response?.data?.code || null;
      setError(message);
      return { success: false, error: message, code };
    }
  }

  async function signUp(email, password, profile) {
    try {
      const { data } = await apiService.auth.register({
        ...profile,
        email,
        password,
      });
      setError("");
      // Do NOT log in until the user verifies their 6-digit email OTP.
      if (data.requires_verification) {
        return {
          success: true,
          requiresVerification: true,
          email: data.email || email,
          message: data.message,
          emailSent: data.email_sent,
        };
      }
      setAuthTokens(data.access_token || data.token, data.csrf_token);
      setUser(data.user);
      return { success: true, requiresVerification: false, data };
    } catch (err) {
      const message =
        err.response?.data?.error ||
        err.response?.data?.detail ||
        "Could not reach HALO.";
      setError(message);
      return { success: false, error: message };
    }
  }

  async function verifyOTP(email, otp) {
    return authenticate(() => apiService.auth.verifyOTP(email, otp));
  }

  async function resendOTP(email) {
    try {
      const { data } = await apiService.auth.resendOTP(email);
      setError("");
      return { success: true, message: data.message };
    } catch (err) {
      const message =
        err.response?.data?.error ||
        err.response?.data?.detail ||
        "Could not resend verification code.";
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
        signUp,
        verifyOTP,
        resendOTP,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}
