# 🔐 Authentication & Security Workflow — HALO

[![Auth](https://img.shields.io/badge/Auth-JWT_%2B_Argon2id-009688)](https://fastapi.tiangolo.com/)
[![Security](https://img.shields.io/badge/CSRF-Double_Submit_Cookie-4169E1)](#️-csrf-protection)
[![Database](https://img.shields.io/badge/Store-Neon_PostgreSQL_(asyncpg)-4169E1)](https://neon.tech/)

Complete authentication, session lifecycle, CSRF protection, email verification, password management, brute-force lockout, and consent-aware RBAC workflow for **HALO v2.0.0**.

> ℹ️ The legacy opaque bearer-token session system has been upgraded to this FastAPI + `asyncpg` + Neon PostgreSQL architecture. Legacy bcrypt hashes remain verifiable and transparently upgrade to **Argon2id** on first login.

---

## 📑 Table of Contents
- [✨ Core Security Features](#-core-security-features)
- [👥 User Roles & Access Rules](#-user-roles--access-rules)
- [🔄 Authentication Lifecycle Diagram](#-authentication-lifecycle-diagram)
- [🛡️ CSRF Protection](#️-csrf-protection)
- [🔁 Refresh Token Rotation & Reuse Detection](#-refresh-token-rotation--reuse-detection)
- [📡 API Endpoints](#-api-endpoints)
- [🗄️ Database Tables Used](#️-database-tables-used)
- [🧩 Key Source Files](#-key-source-files)

---

## ✨ Core Security Features

- 🔑 **Argon2id Password Hashing** via `pwdlib[argon2]` — never stores plaintext passwords.
- ♻️ **Transparent Legacy Bcrypt Upgrade** — existing bcrypt hashes verify securely and immediately rehash to Argon2id on successful login.
- 🎫 **Short-Lived Signed JWT Access Tokens** (PyJWT, HS256, default `15 min`) validating signature, `exp`, `iat`, `nbf`, `iss`, `aud`, `jti`, and `type=access`.
- 🍪 **Rotating HttpOnly Refresh Cookies** (`halo_refresh_token`, default `7 days`, `SameSite=Lax`, `Secure` in production, scoped to `/api/v1/auth`), stored as **SHA-256 hashes only** in Neon PostgreSQL.
- 🧱 **Double-Submit CSRF Protection** on cookie-authenticated `/refresh` and `/logout`.
- 📧 **Hashed 6-Digit Email OTPs** stored using domain-separated **HMAC-SHA256** (`email:purpose:otp`) inside `email_verification_tokens` with `10 min` expiration, delivered asynchronously via SMTP (`email_service.py`).
- 🚫 **Unverified Login Blocking** — accounts with `is_email_verified=false` cannot log in (`403 EMAIL_NOT_VERIFIED`) until their email OTP is verified.
- 🔒 **Brute-Force Lockout** — 5 consecutive failed login attempts lock the account for `15 minutes` (HTTP `429 ACCOUNT_LOCKED`).
- 🚨 **No User Enumeration** — dummy Argon2 verification on unknown emails, identical generic failure messages, and generic `/forgot-password` responses.
- ⏱️ **Rate Limiting** via SlowAPI (Redis-backed when `REDIS_URL` is configured).
- 📝 **Redacted JSON Logging & Audit Trail** (`audit_logs`) — passwords, tokens, cookies, and API keys are never logged.
- 🛡️ **Hardened HTTP Headers** (`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`, `Cache-Control: no-store`, `HSTS` in production).

---

## 👥 User Roles & Access Rules

| Role | Default Assignment | Access Level |
|---|---|---|
| `PATIENT` | Assigned on `/register` | Own profile, health data, reports, medicines, predictions, images, AI conversations, consent grants |
| `DOCTOR` | Promoted by `ADMIN` | Own account + **read-only** access to patient records **only with active `DoctorPatientConsent`** |
| `ADMIN` | Promoted by DB/Admin | Full user management (`GET /api/v1/users`, `PATCH /api/v1/users/{id}/role`) and administrative access |

---

## 🔄 Authentication Lifecycle Diagram

```mermaid
sequenceDiagram
    actor U as User (React Client)
    participant API as FastAPI (/api/v1/auth)
    participant DB as Neon PostgreSQL (asyncpg)
    participant Mail as SMTP (email_service.py)

    U->>API: POST /register (name, email, password, confirmPassword, age?)
    API->>DB: Insert User (Argon2id hash, is_email_verified=false) + PatientHealthProfile
    API->>DB: Insert HMAC-SHA256 6-digit OTP in email_verification_tokens
    API->>Mail: Send verification OTP email (10 min expiry)
    API-->>U: 201 Created (requires_verification: true, no session tokens yet)

    U->>API: POST /verify-otp (email, otp)
    API->>DB: Verify HMAC-SHA256 OTP, mark is_email_verified=true & used_at
    API->>DB: Insert SHA-256 refresh_token_session (token_family_id)
    API-->>U: 200 OK + access_token + HttpOnly refresh cookie + csrf cookie

    U->>API: POST /login (email, password)
    API->>DB: Verify Argon2id (or upgrade legacy bcrypt), lockout & email_verified
    API->>DB: Insert new refresh_token_session + audit_log
    API-->>U: 200 OK + access_token + HttpOnly refresh cookie + csrf cookie

    U->>API: Protected API (Authorization: Bearer access_token)
    API-->>U: 200 OK (verified JWT + active DB user)

    Note over U,API: When access_token expires (401)
    U->>API: POST /refresh (halo_refresh_token cookie + X-CSRF-Token header)
    API->>DB: Validate hash, rotate token, mark old revoked (replaced_by_jti)
    API-->>U: 200 OK + new access_token + rotated cookies
```

---

## 🛡️ CSRF Protection

For cookie-based auth calls (`/api/v1/auth/refresh` and cookie-only `/api/v1/auth/logout`):
1. The server sets a readable cookie: `halo_csrf_token=<random-token>` (`HttpOnly=false`).
2. The centralized Axios client ([client/src/services/api.js](client/src/services/api.js)) reads `halo_csrf_token` and attaches `X-CSRF-Token: <value>`.
3. The server compares cookie vs header in constant time via `secrets.compare_digest`. Mismatches return `401 UNAUTHORIZED`.

---

## 🔁 Refresh Token Rotation & Reuse Detection

- Every `/api/v1/auth/refresh` issues a **new** refresh token inside the same `token_family_id` and marks the old row `is_revoked=true` with `revoked_reason="rotated"` and `replaced_by_jti`.
- If an **already-revoked** refresh token is ever replayed, the server treats it as token theft:
  1. Revokes **every** active session in that `token_family_id` (`revoked_reason="token_reuse_detected"`).
  2. Writes an `auth.refresh_reuse_detected` failure event to `audit_logs`.
  3. Clears auth cookies and returns `401`.

---

## 📡 API Endpoints

| Method | Endpoint | Auth | Description |
|---|---|---|---|
| `POST` | `/api/v1/auth/register` | Public (rate-limited) | Register `PATIENT` account & email 6-digit OTP (no auto-login) |
| `POST` | `/api/v1/auth/verify-otp` | Public (rate-limited) | Verify 6-digit email OTP & issue JWT + cookies |
| `POST` | `/api/v1/auth/resend-otp` | Public (rate-limited) | Invalidate old OTPs & resend fresh 6-digit code |
| `POST` | `/api/v1/auth/login` | Public (rate-limited) | Login (`403 EMAIL_NOT_VERIFIED` if unverified), lockout & cookies |
| `POST` | `/api/v1/auth/refresh` | Refresh cookie + CSRF | Rotate refresh token & return new access JWT |
| `POST` | `/api/v1/auth/logout` | Bearer or Cookie + CSRF | Revoke session family & clear cookies |
| `POST` | `/api/v1/auth/verify-email` | Public | Verify email with single-use token |
| `POST` | `/api/v1/auth/forgot-password` | Public (rate-limited) | Create single-use reset token (no enumeration) |
| `POST` | `/api/v1/auth/reset-password` | Public (rate-limited) | Reset password & revoke all active sessions |
| `POST` | `/api/v1/auth/change-password` | Bearer JWT | Change password & revoke all active sessions |
| `GET` | `/api/v1/auth/me` | Bearer JWT | Return current authenticated user |
| `GET` | `/api/v1/auth/verify` | Bearer JWT | Frontend-compatible session verification |
| `GET` | `/api/v1/auth/sessions` | Bearer JWT | List active refresh sessions for current user |

### Example Login Response
```json
{
  "success": true,
  "token": "eyJhbGciOiJIUzI1NiIs...",
  "access_token": "eyJhbGciOiJIUzI1NiIs...",
  "token_type": "bearer",
  "expires_in": 900,
  "csrf_token": "r4nd0m_csrf_t0k3n",
  "email_verification_required": false,
  "user": {
    "id": "uuid",
    "uid": "uuid",
    "email": "patient@example.com",
    "full_name": "Alex Patient",
    "displayName": "Alex Patient",
    "phone": "+1-555-0100",
    "age": 29,
    "role": "PATIENT",
    "is_email_verified": true,
    "created_at": "2026-12-31T08:00:00Z",
    "metadata": { "creationTime": "2026-12-31T08:00:00Z" }
  }
}
```

---

## 🗄️ Database Tables Used

- `users` — account identity, Argon2id `password_hash`, `role`, `is_active`, `is_email_verified`, `failed_login_attempts`, `locked_until`
- `refresh_token_sessions` — SHA-256 `token_hash`, `jti`, `token_family_id`, `replaced_by_jti`, `is_revoked`, `revoked_reason`, IP & User-Agent
- `email_verification_tokens` — SHA-256 `token_hash`, `expires_at`, `used_at`
- `password_reset_tokens` — SHA-256 `token_hash`, `expires_at`, `used_at`
- `audit_logs` — `auth.register`, `auth.login`, `auth.login_failed`, `auth.login_blocked_lockout`, `auth.refresh_reuse_detected`, `auth.logout`, `auth.password_reset_completed`, `auth.password_changed`

---

## 🧩 Key Source Files

**Backend (`HALO/server/`)**
- `app/core/security.py` — Argon2id hashing, legacy bcrypt upgrade, PyJWT encode/decode, CSRF & SHA-256 helpers
- `app/dependencies/auth.py` — `get_current_user`, `require_roles`, `require_admin`, `ensure_patient_access`
- `app/services/email_service.py` — non-blocking SMTP email sender (`asyncio.to_thread`, Gmail App Password ready)
- `app/services/auth_service.py` — core auth, OTP, cookie, lockout, rotation & password lifecycle logic
- `app/repositories/user_repository.py` — async SQLAlchemy queries for users, tokens & audit logs
- `app/api/v1/endpoints/auth.py` — FastAPI `/api/v1/auth/*` routes

**Frontend (`HALO/client/`)**
- `src/services/api.js` — centralized Axios client (in-memory access JWT, single-flight refresh queue, CSRF header)
- `src/contexts/AuthContext.jsx` — React auth state & silent cookie refresh on mount
- `src/components/ProtectedRoute.jsx` — route guard redirecting unauthenticated users to `/login`
- `src/pages/Login.jsx` & `src/pages/Register.jsx` — sign-in and registration views

---

⬅️ Back to [README.md](README.md) · Next: [HEALTH_PROFILE_DASHBOARD_WORKFLOW.md](HEALTH_PROFILE_DASHBOARD_WORKFLOW.md)
