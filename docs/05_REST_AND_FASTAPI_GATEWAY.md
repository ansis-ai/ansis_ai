# REST & FastAPI Gateway

Provided by **`ansis_ai_rest`**, this module exposes high-performance HTTP/SSE APIs built on **OCA `fastapi`** and **OCA `base_rest`** for external agents, web apps, CLI tools, and webhooks.

---

## 1. FastAPI Endpoints & OpenAPI Documentation

Configured via `fastapi.endpoint` (`data/fastapi_endpoint_data.xml`), the FastAPI router publishes automatic interactive documentation at:

- **Swagger UI:** `/api/v1/docs`
- **ReDoc:** `/api/v1/redoc`

### Core Routes (`routers/agent_router.py`, `routers/knowledge_router.py`)

| Method & Path | Purpose |
| :--- | :--- |
| `POST /api/v1/ai/agent/chat` | Standard synchronous/completed chat turn |
| `POST /api/v1/ai/agent/chat/stream` | Live token-by-token streaming over **Server-Sent Events (SSE)** |
| `POST /api/v1/ai/agent/tools/execute` | Execute registered agent skills/tools directly under the caller's user security context |
| `GET /api/v1/ai/agent/session/{id}/history` | Retrieve structured conversation history and tool call trace |
| `POST /api/v1/ai/knowledge/search` | Vector cosine similarity search over `ai.knowledge.chunk` |

---

## 2. OCA `base_rest` & JSON Controllers

- **`controllers/services/agent_service.py` & `knowledge_service.py`:** Expose standardized OCA `base_rest` service components for external ERP integrators.
- **`controllers/main.py`:** Lightweight native Odoo JSON endpoints for simple webhook and `curl` automation.
