# ANSIS AI Agent Suite — Odoo 18.0 Documentation

Welcome to the documentation portal for the **ANSIS AI Agent Suite** (`18.0.2.2.0`, `LGPL-3`) for **Odoo 18.0 Community Edition**.

Built around the **Hermes Agentic Architecture** and a native **Conduit-Style OWL 2 Workspace**, this 7-addon suite turns AI assistants into first-class **Virtual Users (`res.users`)** inside Odoo with multi-provider LLMs (Google Gemini Interactions API, Ollama Cloud, Local Ollama, OpenAI, Anthropic), optional **Google ADK (`google-adk`)** multi-agent workflows, `SOUL.md` & `AGENTS.md` personas, PostgreSQL `pgvector` semantic memory & RAG, exact per-message/task/record cost tracking, extensible HTTP/CLI/MCP tools, Discuss `@mentions`, and a streaming FastAPI gateway.

---

## Suite Modules

| Module | Summary |
| :--- | :--- |
| **`ansis_ai_base`** | Virtual `res.users` agents, `SOUL.md` / `AGENTS.md` / `USER.md`, `pgvector` HNSW `ai.agent.memory`, multi-provider Fernet BYOK (`ai.user.api.key`), `llm.model.price`, `ai.usage.log`, OpenAI/Ollama Cloud SSE streaming, extensible `ai.skill` (`http_api`, `cli_command`, `mcp_tool`), `ai.mcp.server`, and `ai.workspace.adapter` |
| **`ansis_ai_gemini`** | Official `google-genai >= 3.8.0` `v1` Interactions API engine (`gemini-4-hydrogen`, `gemini-4-neon`, `gemini-4-carbon`, `gemini-3.5-flash-lite`, `gemini-embedding-2` w/ `output_dimensionality=1536`), multimodal attachments & Google Search grounding |
| **`ansis_ai_workspace`** | Conduit-style 3-pane OWL 2 Workspace (`ansis_ai_workspace.app`), Systray Quick-Ask Drawer (`Alt+Shift+A`) with active-record `Viewing` chip, hybrid SSE + `bus.bus`, inline Needs You approvals, 4-provider BYOK tabs, self-service `USER.md` & Persona/Tools inspector |
| **`ansis_ai_adk`** | Optional Google ADK (`google-adk`) + `LiteLlm` runtime behind `ai.workspace.adapter`: `SequentialAgent` / `ParallelAgent` / `LoopAgent` workflows, `OdooSessionService`, `OdooPgVectorMemoryService`, Needs You callback gate & cost ledger |
| **`ansis_ai_knowledge`** | Knowledge collections & `ai.knowledge.chunk` with PostgreSQL `pgvector` HNSW (1536-dim) + Python cosine fallback |
| **`ansis_ai_discuss`** | Odoo Discuss 1:1 DMs, `@Agent` channel/chatter mentions & approval alerts |
| **`ansis_ai_rest`** | OCA `fastapi` SSE token streaming, OpenAPI/Swagger (`/api/v1/docs`) & OCA `base_rest` services |

---

## Chapters

- **[Requirements & Spec](08_REQUIREMENTS_AND_SPEC.md)** — Canonical PRD, architecture, multi-provider & security requirements, and Phased Delivery Matrix
- **[Getting Started](01_GETTING_STARTED.md)** — Prerequisites, Python/OCA dependencies, `pgvector`, and installation
- **[Conduit Workspace & Providers](09_CONDUIT_WORKSPACE_AND_PROVIDERS.md)** — Quick-Ask (`Alt+Shift+A`), BYOK Settings UI, Ollama Cloud / Gemini setup, cost reports & tools
- **[Core Engine](02_AI_CORE_ENGINE.md)** — Virtual users, `SOUL.md`/`AGENTS.md`, `pgvector` memory, pricing ledger, skills, MCP servers & workspace adapter
- **[pgvector Memory & Knowledge RAG](03_PGVECTOR_KNOWLEDGE_RAG.md)** — Shared 1536-dim HNSW indexing across `ai.agent.memory` & `ai.knowledge.chunk`
- **[Discuss & Chatter](04_DISCUSS_AND_CHATTER.md)** — Conversational DMs, `@mentions`, and async `queue_job` execution
- **[REST & FastAPI Gateway](05_REST_AND_FASTAPI_GATEWAY.md)** — Streaming chat, tools execution & OpenAPI endpoints
- **[Security, BYOK & Approvals](06_SECURITY_AND_APPROVALS.md)** — Fernet BYOK isolation, `human_user` context, Needs You scopes, SSRF & CLI allowlists
- **[Google ADK Runtime](10_GOOGLE_ADK_RUNTIME.md)** — Optional multi-agent pipelines (`Sequential`/`Parallel`/`Loop`), `LiteLlm` routing & ADK services
- **[Architecture & Developer](07_ARCHITECTURE_AND_DEVELOPER.md)** — Dependency graph, `ai.workspace.adapter`, cursor-safe SSE & Stage 1 test runner
