# Technical Implementation & Architecture Guide

## 1. Module Dependency Graph

```text
base, mail, queue_job
 └── ansis_ai_base                    (Core Virtual Users, Skills, Planning, Memory, Approvals, LLM Providers)
      ├── ansis_ai_knowledge          (ai.knowledge.chunk + pgvector HNSW 1536-dim + Python cosine fallback)
      ├── ansis_ai_discuss            (discuss.channel & mail.message @mentions / DMs)
      └── ansis_ai_rest (+ base_rest, fastapi)  (FastAPI SSE streaming, Swagger, base_rest services)
```

---

## 2. Core Design Decisions

### Virtual Users & Human Security Boundary (`ansis_ai_base`)
- AI Agents are real `res.users` records assigned to `ansis_ai_base.group_ai_agent` with constrained permissions and persona prompts (`SOUL.md` / `ai.agent.role`).
- Every skill or ERP tool invocation switches environment to the invoking human user (`self.env(user=human_user)`) rather than elevating with `sudo()`, guaranteeing all Odoo record rules and ACLs of the human caller are enforced.
- Sensitive operations route through `ai.agent.approval`, pausing execution until a human reviewer confirms or rejects.

### Multi-Provider LLM & Async Runtime
- `llm.provider` abstracts Anthropic, OpenAI, Ollama, and custom OpenAI-compatible gateways with centralized API key/model configuration.
- Long-running reasoning turns (`ai.agent.processor` / `ai.agent.run`) enqueue onto `queue_job` workers so HTTP/Discuss workers never block.
- Complex requests decompose into tracked `ai.agent.todo` checklists and isolated child `ai.agent.subtask` runs.

### Hybrid pgvector + Python Fallback RAG (`ansis_ai_knowledge`)
- On databases with PostgreSQL `pgvector`, `hooks.py` and `migrations/18.0.1.0.0/post-migration.py` provision a 1536-dimension vector column and HNSW cosine index on `ai.knowledge.chunk`.
- If `pgvector` is unavailable in a lightweight dev/staging PostgreSQL container, search transparently falls back to pure-Python cosine similarity over stored JSON vectors without breaking installs.

### Streaming FastAPI & REST (`ansis_ai_rest`)
- Registers an OCA `fastapi.endpoint` (`data/fastapi_endpoint_data.xml`) exposing typed Pydantic request/response schemas (`routers/schemas.py`):
  - `POST /api/v1/ai/agent/chat`
  - `POST /api/v1/ai/agent/chat/stream` (SSE token streaming)
  - `POST /api/v1/ai/agent/tools/execute`
  - `GET /api/v1/ai/agent/session/{id}/history`
  - `POST /api/v1/ai/knowledge/search`
- Also mounts OCA `base_rest` services (`agent_service.py`, `knowledge_service.py`) and HTTP controllers (`controllers/main.py`).
