# Ansis AI Agent: REST API & FastAPI Gateway (`ansis_ai_rest`)

**Ansis AI Rest** exposes modern, high-performance REST APIs for AI Virtual Users in Odoo 18, supporting both **OCA `fastapi`** and **OCA `base_rest`**.

---

## ⚡ OCA `fastapi` Endpoints (Mounted at `/api/v1`)

- **Interactive Swagger Documentation**: `GET /api/v1/docs`
- **ReDoc Interactive Reference**: `GET /api/v1/redoc`

### Core AI Routes:
| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `POST` | `/api/v1/ai/agent/chat` | Enqueue an asynchronous agent reasoning run via `queue_job`. |
| `POST` | `/api/v1/ai/agent/chat/stream` | **Live Word-by-Word Token Streaming** using Server-Sent Events (SSE / `StreamingResponse`). |
| `POST` | `/api/v1/ai/agent/tools/execute` | Execute an Odoo tool/skill directly in the human user's context. |
| `GET` | `/api/v1/ai/agent/session/{id}/history` | Retrieve structured session message history. |
| `POST` | `/api/v1/ai/knowledge/search` | Perform pgvector cosine similarity search across knowledge chunks. |

---

## 🔌 Dual Compatibility: OCA `base_rest` & Native HTTP
In addition to FastAPI, the module also supports:
- **OCA `base_rest`**: Standardized RestServices at `/api/v1/ai-agent/...` and `/api/v1/ai-knowledge/...`.
- **Native JSON HTTP**: Simple JSON endpoints at `/api/agent/run`, `/api/agent/tool/execute`, `/api/knowledge/search` for lightweight cURL scripts and external webhooks.

---

## 📦 Dependencies
- Odoo: `ansis_ai_base`, `base_rest` (OCA), `fastapi` (OCA)
- Python: `pydantic`, `requests`
