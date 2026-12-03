# ANSIS AI Agent Suite — Odoo 18.0 Documentation

Welcome to the documentation portal for the **ANSIS AI Agent Suite** (`18.0.1.0.0`, `LGPL-3`) for **Odoo 18.0 Community Edition**.

Built around the **Hermes Agentic Architecture**, this 4-addon suite turns AI assistants into first-class **Virtual Users (`res.users`)** inside Odoo with scoped security permissions, human-in-the-loop approvals, persistent memory, PostgreSQL `pgvector` RAG, Odoo Discuss integration, and a live streaming FastAPI gateway.

---

## Suite Modules

| Module | Summary |
| :--- | :--- |
| **`ansis_ai_base`** | Virtual `res.users` agents, `SOUL.md` & `USER.md`, `ai.skill`, `ai.agent.todo`, sub-agents, approvals, memory, crons, LLM providers |
| **`ansis_ai_knowledge`** | Knowledge collections & `ai.knowledge.chunk` with PostgreSQL `pgvector` HNSW (1536-dim) + Python cosine fallback |
| **`ansis_ai_discuss`** | Odoo Discuss 1:1 DMs, `@Agent` channel/chatter mentions & approval alerts |
| **`ansis_ai_rest`** | OCA `fastapi` SSE token streaming, OpenAPI/Swagger (`/api/v1/docs`) & OCA `base_rest` services |

---

## Chapters

- **[Getting Started](01_GETTING_STARTED.md)** — Prerequisites, OCA modules, `pgvector`, and installation
- **[Core Engine](02_AI_CORE_ENGINE.md)** — Virtual users, personas, skills, todo plans, sub-agents & LLM providers
- **[pgvector Knowledge Base (RAG)](03_PGVECTOR_KNOWLEDGE_RAG.md)** — Chunk indexing, embeddings & `odoo_knowledge_search`
- **[Discuss & Chatter](04_DISCUSS_AND_CHATTER.md)** — Conversational DMs, `@mentions`, and async `queue_job` execution
- **[REST & FastAPI Gateway](05_REST_AND_FASTAPI_GATEWAY.md)** — Streaming chat, tools execution & OpenAPI endpoints
- **[Security & Approvals](06_SECURITY_AND_APPROVALS.md)** — Role hierarchy, human user context & HITL approval workflow
- **[Architecture & Developer](07_ARCHITECTURE_AND_DEVELOPER.md)** — Dependency graph, extending skills & docs workflow
