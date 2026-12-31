import axios from "axios";

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || "/api/v1";

// Keep short-lived access tokens strictly in memory (never store refresh tokens in Web Storage).
let inMemoryAccessToken = null;
let inMemoryCsrfToken = null;

export function setAuthTokens(accessToken, csrfToken) {
  inMemoryAccessToken = accessToken || null;
  if (csrfToken !== undefined) {
    inMemoryCsrfToken = csrfToken || null;
  }
}

export function clearAuthTokens() {
  inMemoryAccessToken = null;
  inMemoryCsrfToken = null;
}

export function getAccessToken() {
  return inMemoryAccessToken;
}

export function readCookie(name) {
  if (typeof document === "undefined") return null;
  const escaped = name.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const match = document.cookie.match(new RegExp(`(?:^|; )${escaped}=([^;]*)`));
  return match ? decodeURIComponent(match[1]) : null;
}

export function getCsrfToken() {
  return inMemoryCsrfToken || readCookie("halo_csrf_token");
}

export const api = axios.create({
  baseURL: API_BASE_URL,
  timeout: 35000,
  withCredentials: true,
});

api.interceptors.request.use((config) => {
  if (inMemoryAccessToken) {
    config.headers = config.headers || {};
    config.headers.Authorization = `Bearer ${inMemoryAccessToken}`;
  }
  const csrf = getCsrfToken();
  const url = config.url || "";
  if (csrf && (url.includes("/auth/refresh") || url.includes("/auth/logout"))) {
    config.headers = config.headers || {};
    config.headers["X-CSRF-Token"] = csrf;
  }
  return config;
});

let refreshPromise = null;
let onUnauthorizedCallback = null;

export function registerUnauthorizedHandler(handler) {
  onUnauthorizedCallback = handler;
}

export async function refreshAccessToken() {
  if (!refreshPromise) {
    const csrf = getCsrfToken();
    refreshPromise = api
      .post(
        "/auth/refresh",
        {},
        {
          headers: csrf ? { "X-CSRF-Token": csrf } : {},
          _skipAuthRefresh: true,
        },
      )
      .then(({ data }) => {
        setAuthTokens(data.access_token || data.token, data.csrf_token);
        return data;
      })
      .finally(() => {
        refreshPromise = null;
      });
  }
  return refreshPromise;
}

api.interceptors.response.use(
  (response) => response,
  async (error) => {
    const original = error.config;
    const status = error.response?.status;
    const url = original?.url || "";
    const isAuthEndpoint =
      url.includes("/auth/login") ||
      url.includes("/auth/register") ||
      url.includes("/auth/verify-otp") ||
      url.includes("/auth/resend-otp") ||
      url.includes("/auth/refresh") ||
      url.includes("/auth/forgot-password") ||
      url.includes("/auth/reset-password");

    if (
      status === 401 &&
      original &&
      !original._retry &&
      !original._skipAuthRefresh &&
      !isAuthEndpoint &&
      getCsrfToken()
    ) {
      original._retry = true;
      try {
        const refreshed = await refreshAccessToken();
        const nextToken = refreshed.access_token || refreshed.token;
        original.headers = original.headers || {};
        original.headers.Authorization = `Bearer ${nextToken}`;
        return api(original);
      } catch (refreshError) {
        clearAuthTokens();
        if (onUnauthorizedCallback) onUnauthorizedCallback();
        return Promise.reject(refreshError);
      }
    }
    return Promise.reject(error);
  },
);

export const testConnection = () => api.get("/health").then((r) => r.data);

const updateSection = (section) => (uid, data) =>
  api.put(`/users/${uid}/${section}`, data);

export const apiService = {
  auth: {
    register: (payload) => api.post("/auth/register", payload),
    verifyOTP: (email, otp) => api.post("/auth/verify-otp", { email, otp }),
    resendOTP: (email) => api.post("/auth/resend-otp", { email }),
    login: (payload) => api.post("/auth/login", payload),
    refresh: () => refreshAccessToken(),
    logout: () => api.post("/auth/logout", {}),
    me: () => api.get("/auth/me"),
    changePassword: (payload) => api.post("/auth/change-password", payload),
    forgotPassword: (email) => api.post("/auth/forgot-password", { email }),
    resetPassword: (payload) => api.post("/auth/reset-password", payload),
    verifyEmail: (token) => api.post("/auth/verify-email", { token }),
  },
  dashboard: {
    getSummary: () => api.get("/dashboard/summary"),
  },
  profile: {
    getCompleteProfile: (uid) => api.get(`/users/${uid}/profile`),
    updatePersonalInfo: updateSection("profile"),
    updateHealthProfile: updateSection("health"),
    updateSettings: updateSection("settings"),
    addActivity: updateSection("activity"),
    async uploadProfilePicture(uid, file) {
      const photoURL = await new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve(reader.result);
        reader.onerror = reject;
        reader.readAsDataURL(file);
      });
      return updateSection("profile")(uid, { photoURL });
    },
  },
  reports: {
    list: () => api.get("/reports"),
    get: (id) => api.get(`/reports/${id}`),
    analyze: (file) => {
      const formData = new FormData();
      formData.append("file", file);
      return api.post("/reports/analyze", formData);
    },
    remove: (id) => api.delete(`/reports/${id}`),
  },
  medicines: {
    checkInteractions: (medicines, notes) =>
      api.post("/medicines/interactions", { medicines, notes }),
    history: () => api.get("/medicines/interactions/history"),
    analyzeImage: (file) => {
      const formData = new FormData();
      formData.append("file", file);
      return api.post("/medicines/analyze-image", formData);
    },
  },
  predictions: {
    predictHealthRisk: (payload) => api.post("/predictions/health-risk", payload),
    history: () => api.get("/predictions/health-risk/history"),
  },
  medicalImages: {
    list: () => api.get("/medical-images"),
    classify: (file, categoryHint) => {
      const formData = new FormData();
      formData.append("file", file);
      if (categoryHint) formData.append("category_hint", categoryHint);
      return api.post("/medical-images/classify", formData);
    },
  },
  ai: {
    diagnose: (symptoms, language) =>
      api.post("/ai/diagnosis", { symptoms, language }),
    createConversation: (title, language) =>
      api.post("/ai/conversations", { title, language }),
    listConversations: () => api.get("/ai/conversations"),
    getConversation: (id) => api.get(`/ai/conversations/${id}`),
    sendMessage: (id, message, language) =>
      api.post(`/ai/conversations/${id}/messages`, { message, language }),
  },
};
