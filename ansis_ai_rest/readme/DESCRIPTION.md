This module exposes REST API and Server-Sent Events (SSE) endpoints for AI Virtual Users and Knowledge RAG in Odoo 18.0 Community (`LGPL-3`), built on **OCA `fastapi`** and **OCA `base_rest`**.

Key capabilities:

- **OCA `fastapi` Endpoints (`/api/v1`):**
  - `POST /api/v1/ai/agent/chat` — Enqueue an asynchronous agent run via `queue_job`.
  - `POST /api/v1/ai/agent/chat/stream` — Live token-by-token SSE streaming (`StreamingResponse`).
  - `POST /api/v1/ai/agent/tools/execute` — Execute an Odoo `ai.skill` inside the human user's security context.
  - `GET /api/v1/ai/agent/session/{id}/history` — Fetch structured session conversation history.
  - `POST /api/v1/ai/knowledge/search` — Semantic search across knowledge chunks.
  - Interactive OpenAPI Swagger (`/api/v1/docs`) and ReDoc (`/api/v1/redoc`).
- **OCA `base_rest` Services & Native JSON Controllers:** Standardized `base_rest` services (`/api/v1/ai-agent/...`, `/api/v1/ai-knowledge/...`) plus lightweight JSON HTTP endpoints (`/api/agent/run`, `/api/agent/tool/execute`, `/api/knowledge/search`).
