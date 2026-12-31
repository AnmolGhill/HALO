# 🤖 AI Healthcare Assistant & Symptom Checker Workflow — HALO

[![AI](https://img.shields.io/badge/AI-Google_Gemini_(google--genai)-009688)](https://ai.google.dev/)
[![Languages](https://img.shields.io/badge/Languages-EN_%7C_HI_%7C_PA_%7C_OR-4169E1)](#-supported-languages)
[![Database](https://img.shields.io/badge/Store-Neon_PostgreSQL_(asyncpg)-4169E1)](https://neon.tech/)

Server-side **Google Gemini** symptom guidance and persistent, user-isolated multi-turn healthcare chat for **HALO v2.0.0**.

> ⚠️ The Gemini API key lives **strictly** in `server/.env` and is never exposed to the React frontend.

---

## 📑 Table of Contents
- [✨ Core Features](#-core-features)
- [🌍 Supported Languages](#-supported-languages)
- [🔄 Conversation Flow Diagram](#-conversation-flow-diagram)
- [🛡️ Safety & XSS Protection](#️-safety--xss-protection)
- [📡 API Endpoints](#-api-endpoints)
- [🗄️ Database Tables Used](#️-database-tables-used)
- [🧩 Key Source Files](#-key-source-files)

---

## ✨ Core Features

- 🩺 **Symptom Guidance** (`/api/v1/ai/diagnosis`): accepts selected/typed symptoms + language, returns structured HTML guidance highlighting **urgent emergency warning signs first**, safe next steps, and professional care advice.
- 💬 **Persistent Multi-Turn Chat** (`/api/v1/ai/conversations`): every symptom check and chat thread is stored in Neon PostgreSQL (`ai_conversations` & `ai_messages`) using the last 16 messages as rolling context.
- 🔒 **Strict User Isolation**: users can only read or post messages to conversations where `conversation.user_id == current_user.id` (`403 FORBIDDEN` otherwise).
- ⏱️ **Bounded Retries & Timeouts**: `GeminiService` retries transient `502`/`503`/`504` failures up to 2 times with exponential backoff and enforces `GEMINI_TIMEOUT_SECONDS` (default `30s`).

---

## 🌍 Supported Languages

| Code | Language |
|---|---|
| `en` | English (default) |
| `hi` | Hindi |
| `pa` | Punjabi |
| `or` | Odia |

---

## 🔄 Conversation Flow Diagram

```mermaid
sequenceDiagram
    actor U as Patient (Chatbot.jsx)
    participant API as FastAPI (/api/v1/ai)
    participant DB as Neon PostgreSQL (asyncpg)
    participant G as Google Gemini API

    U->>API: POST /diagnosis (symptoms, language="hi")
    API->>G: generate_content(safety system prompt + symptom data)
    G-->>API: HTML guidance (warning signs first)
    API->>DB: Save AIConversation + user/assistant AIMessage rows
    API-->>U: 200 OK (response HTML + disclaimer + conversation_id)
    Note over U: React sanitizes HTML with DOMPurify before rendering
```

---

## 🛡️ Safety & XSS Protection

- **Prompt Guardrails**: treats user input strictly as symptom/query data; forbids claiming a confirmed diagnosis or prescribing medications; highlights emergency signs (chest pain, severe breathing difficulty, stroke signs) first.
- **Client XSS Sanitization**: `client/src/pages/Chatbot.jsx` sanitizes returned HTML with **DOMPurify**, allowing only safe tags (`p`, `div`, `br`, `ol`, `ul`, `li`, `b`, `strong`, `h2`, `h3`, `hr`) and zero attributes (`ALLOWED_ATTR: []`).
- **Rate Limiting**: protected by `AI_RATE_LIMIT` (default `10/minute`).

---

## 📡 API Endpoints

| Method | Endpoint | Auth | Description |
|---|---|---|---|
| `POST` | `/api/v1/ai/diagnosis` | Bearer JWT (AI rate-limited) | One-shot symptom guidance + persists conversation |
| `POST` | `/api/v1/ai/conversations` | Bearer JWT | Create a new empty chat thread |
| `GET` | `/api/v1/ai/conversations` | Bearer JWT | List current user's conversations |
| `GET` | `/api/v1/ai/conversations/{id}` | Owner only | Fetch conversation with ordered messages |
| `POST` | `/api/v1/ai/conversations/{id}/messages` | Owner only (AI rate-limited) | Append user turn, call Gemini with context, save reply |

---

## 🗄️ Database Tables Used

- `ai_conversations` — `id`, `user_id`, `title`, `language`, `created_at`, `updated_at`
- `ai_messages` — `id`, `conversation_id`, `role` (`user` | `assistant`), `content`, `created_at`

---

## 🧩 Key Source Files

**Backend (`HALO/server/`)**
- `app/services/gemini_service.py` — `GeminiService`, `MEDICAL_DISCLAIMER`, retry & timeout wrapper
- `app/services/ai_assistant_service.py` — `LANGUAGE_MAP`, `AIAssistantService`
- `app/models/conversation.py` & `app/schemas/ai_assistant.py`
- `app/api/v1/endpoints/ai_assistant.py`

**Frontend (`HALO/client/`)**
- `src/pages/Chatbot.jsx` — symptom picker, language integration, DOMPurify rendering
- `src/contexts/LanguageContext.jsx` — `en`, `hi`, `pa`, `or` UI translations
- `src/services/api.js` — `apiService.ai.*`

---

⬅️ Previous: [MEDICAL_IMAGE_CLASSIFICATION_WORKFLOW.md](MEDICAL_IMAGE_CLASSIFICATION_WORKFLOW.md) · Next: [DATABASE_AND_DEPLOYMENT_GUIDE.md](DATABASE_AND_DEPLOYMENT_GUIDE.md)
