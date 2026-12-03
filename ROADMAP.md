# Product & Engineering Roadmap: ANSIS AI Agent Suite

This roadmap tracks delivered capabilities (`18.0.1.0.0`) and planned evolution for **`ansis_ai`** on Odoo 18.0 Community Edition (`LGPL-3`).

---

## Release Horizons

| Horizon | Target Scope | Status |
| :--- | :--- | :--- |
| **v18.0.1.0.0** | 4-addon Hermes Virtual User suite (`base`, `knowledge` pgvector RAG, `discuss` `@mentions`, `rest` FastAPI SSE) + Zensical Option A docs | **DONE** |
| **v18.0.2.0.0** | Automated `TransactionCase` suite + mock LLM provider harness, MCP bridge endpoint, attachment OCR/PDF ingestion for RAG | Planned |
| **v18.0.3.0.0** | Multi-agent swarm orchestration, per-role token & cost budgets, audit analytics dashboard | Planned |
| **v20.0.1.0.0** | Forward-port to `20.0` integrating with Odoo 20 native MCP & `mail_tracking` | Planned |

---

## Delivered in v18.0.1.0.0

### Core Engine (`ansis_ai_base`)
- Virtual `res.users` AI agents bound to role templates (`ai.agent.role`) and `SOUL.md` personas
- Multi-provider LLM connector (`llm.provider`: OpenAI, Anthropic, Ollama, Hermes/OpenAI-compatible)
- Dynamic skill execution (`ai.skill`, `ai.skill.action`) running inside invoking user's security context
- Session management (`ai.agent.session`, `ai.agent.message`), todo decomposition (`ai.agent.todo`), sub-agent delegation (`ai.agent.subtask`)
- Human-in-the-loop approval gates (`ai.agent.approval`), memory & user profiles (`ai.agent.memory`, `ai.user.profile`), and scheduled crons (`ai.agent.cron`)

### Vector Knowledge RAG (`ansis_ai_knowledge`)
- Chunk storage (`ai.knowledge.chunk`) with PostgreSQL `pgvector` 1536-dim HNSW index + `post_init_hook` / migration setup
- Automatic pure-Python cosine similarity fallback when `pgvector` extension is absent
- Async `queue_job` embedding generation & `odoo_knowledge_search` agent skill

### Discuss & Chatter (`ansis_ai_discuss`)
- 1:1 Direct Messages & `@AgentName` mentions in channels/chatter via `discuss.channel` and `mail.message`
- Async `queue_job` dispatch & inline approval cards

### FastAPI & REST Gateway (`ansis_ai_rest`)
- Live token streaming (`POST /api/v1/ai/agent/chat/stream`), chat, tool execution, session history & semantic search routers
- Interactive Swagger UI (`/api/v1/docs`), ReDoc (`/api/v1/redoc`), and OCA `base_rest` services
