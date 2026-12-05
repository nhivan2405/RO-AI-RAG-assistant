# Rô AI backend API contract for React integration

Base URL: `http://127.0.0.1:8000`. Swagger: `/docs`; OpenAPI JSON: `/openapi.json`. JSON requests and responses use UTF-8. The application is local and single-user per account; each account has its own documents and conversations.

## Authentication

Register and login accept `{ "email": "...", "password": "..." }`. Login returns `{ access_token, token_type: "bearer", expires_at, user }`. Send `Authorization: Bearer <access_token>` on protected requests. Keep the token in frontend memory; do not put it in URLs or logs. Logout revokes the current token. The backend does not use session cookies.

| Method | Path | Result |
| --- | --- | --- |
| `POST` | `/api/auth/register` | `201` user metadata |
| `POST` | `/api/auth/login` | `200` bearer token and user |
| `GET` | `/api/auth/me` | `200` current user |
| `POST` | `/api/auth/logout` | `204` token revoked |
| `GET` | `/api/health` | `200` non-sensitive readiness |

## Documents

`POST /api/documents` uses `multipart/form-data` field `file` and returns `{ document, reused }`. `document` includes `id`, `filename`, `mime_type`, `size_bytes`, `status`, `index_chunk_count`, `indexed_at`, `created_at`, `updated_at`; it never includes a local path. Upload accepts text-extractable PDF, DOCX, TXT and Markdown (MD). Configured quotas: 100 MiB/file, 1,000 active documents/user, 10 GiB retained originals/user. A duplicate *within the same account* returns its active document with `reused: true`.

| Method | Path | Result |
| --- | --- | --- |
| `POST` | `/api/documents` | `200` stored or reused document |
| `GET` | `/api/documents` | `200` `{ documents: [...] }` |
| `GET` | `/api/documents/{id}` | `200` owned document metadata |
| `POST` | `/api/documents/{id}/index` | `200` indexed or reused document; synchronous operation |
| `DELETE` | `/api/documents/{id}` | `204` soft deletion; original file retained, vectors removed |

Use `status === "indexed"` before chat. After deletion, document detail and chat selection return `404`. Reused uploads do not require re-embedding when already indexed.

## Conversations and citations

`POST /api/conversations/chat` accepts `{ "question": "...", "document_ids": ["..."], "conversation_id": "optional", "calculation_expression": "optional", "learning_intent": "qa|summary|explanation|quiz" }`. `learning_intent` is optional; natural-language intent is inferred when omitted. One or more indexed document IDs invoke account-scoped retrieval. Document-based summary, explanation and quiz requests require selected indexed documents and never fall through to system guide retrieval. An empty list invokes built-in guide retrieval only for guide/general questions unless the question is a calculation or clearly requests a document. `qa` uses semantic Top-K; `summary` reads ordered chunks in bounded groups; topic-specific `explanation` and `quiz` use semantic retrieval, while whole-document quiz reads a bounded ordered sample. Existing retrieval threshold and MiniLM model remain unchanged.

The response is `{ conversation, user_message, assistant_message }`. Each message has `id`, `role`, `content`, `citations`, `retrieved_chunk_count`, `created_at`. `retrieved_chunk_count` records chunks considered and is separate from `citations`, which contain only sources actually cited by a grounded answer (or the evidence shown by extractive fallback). Each citation has `citation_id`, `document_id`, `filename`, `excerpt`, `page`, `section`, `chunk_id`; optional location fields may be `null`. A citation's ID corresponds to `[n]` in the answer or extracted evidence. The server derives `user_id` from the bearer token; clients never send it.

| Method | Path | Result |
| --- | --- | --- |
| `POST` | `/api/conversations` | `201` conversation from `{ "title": "..." }` |
| `GET` | `/api/conversations` | `200` owned conversation list |
| `GET` | `/api/conversations/{id}` | `200` conversation and ordered messages |
| `POST` | `/api/conversations/chat` | `200` persisted user and assistant messages |
| `DELETE` | `/api/conversations/{id}` | `204` soft deletion |

The assistant may return an insufficient-evidence message, a generation-failure message, or text beginning `Trích xuất từ tài liệu (Gemini tạm thời không khả dụng):`. The latter is **extractive fallback**, not Gemini generation. The frontend should show that label and citation list distinctly. Calculator responses begin `Kết quả số học đã xác minh:` and have no citations.

## Errors and browser access

`401` means missing, expired or revoked bearer session. `404` also covers resources owned by another account. Invalid file or input returns `400`; quota/size violations return `413`; unavailable original storage returns `507`; indexing/deletion failures return `500` with safe details. FastAPI schema validation returns `422`.

CORS allows only `http://localhost:5173` and `http://127.0.0.1:5173` by default. Allowed methods are `GET`, `POST`, `DELETE`, `OPTIONS`; allowed headers are `Authorization` and `Content-Type`. Credentials mode is disabled because authentication uses bearer headers. Configure additional origins explicitly in `config.yaml` before deploying a frontend elsewhere. No public deployment contract is claimed.
