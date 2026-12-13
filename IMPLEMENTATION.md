# Technical Implementation & Architecture Guide

## 1. Module Dependency Graph

```text
base, mail, queue_job
 └── ansis_ai_base                    (Core Virtual Users, SOUL/AGENTS, pgvector Memory, BYOK, Pricing, Skills, MCP, Adapter)
      ├── ansis_ai_gemini             (Google Gemini SDK v1 Interactions API, File Bridge, gemini-embedding-2)
      ├── ansis_ai_workspace          (+ web, bus: 3-Pane OWL 2 Workspace, Quick-Ask Drawer Alt+Shift+A, SSE)
      │    └── ansis_ai_adk           (Optional Google ADK + LiteLlm Multi-Agent Runtime behind adapter)
      ├── ansis_ai_knowledge          (ai.knowledge.chunk + pgvector HNSW 1536-dim + Python cosine fallback)
      ├── ansis_ai_discuss            (discuss.channel & mail.message @mentions / DMs)
      └── ansis_ai_rest (+ base_rest, fastapi)  (FastAPI SSE streaming, Swagger, base_rest services)
```

---

## 2. Core Design Decisions

### Virtual Users, `SOUL.md` / `AGENTS.md` & Human Security Boundary (`ansis_ai_base`)
- AI Agents are real `res.users` records assigned to `ansis_ai_base.group_ai_agent` with two-layer persona/guardrail prompts (`SOUL.md` + `AGENTS.md`) and user profiles (`USER.md`).
- Every ERP skill runs inside the invoking human user's environment (`self.env(user=human_user)`), guaranteeing all Odoo record rules and ACLs stay enforced.
- Sensitive operations route through `ai.agent.approval` supporting **Allow once**, **Allow for this chat** (`ai.session.skill.grant`), and **Deny** scopes.

### Multi-Provider LLM, BYOK Vault, Pricing & Cursor-Safe SSE Streaming
- `ai.user.api.key` encrypts per-user API keys across `gemini`, `ollama`, `openai`, `anthropic`, `generic_openai`, and `hermes` via Fernet (`ansis_ai.encryption_key`) with strict owner-only `ir.rule`.
- `llm.provider` supports Google Gemini (`ansis_ai_gemini` via `google-genai >= 3.8.0` `v1` Interactions API, stateless default `gemini_store_interactions=False`), Ollama Cloud (`https://ollama.com/v1`, `gemma4:31b`), keyless Local Ollama (`localhost`/`127.0.0.1`), OpenAI, Anthropic, and compatible proxies.
- `llm.model.price` (`per_token`, `subscription`, `free_local`) and `ai.usage.log` attribute every response to `message_id`, `session_id`, `todo_id`, `subtask_id`, `cron_id`, and `res_model`/`res_id`.
- `/ansis_ai/workspace/stream` opens short-lived `registry.cursor()` transactions per DB step so PostgreSQL connections are released before external Gemini or OpenAI/Ollama Cloud SSE streaming (`iter_openai_sse_stream`).

### Hybrid `pgvector` + Python Fallback Semantic Memory & RAG
- `ansis_ai_base/hooks.py` provisions `ai_agent_memory_embedding` (`vector(1536)` + HNSW) with `cr.savepoint()`, backing `ai.agent.memory.semantic_search()` and `recall_for_prompt()`. `ansis_ai_gemini` passes `output_dimensionality=1536` to `gemini-embedding-2`.
- `ansis_ai_knowledge` provisions `1536`-dim HNSW indexing on `ai.knowledge.chunk`. Both layers degrade gracefully to pure-Python cosine similarity when `pgvector` is absent.

### Extensible Tooling (`http_api`, `cli_command`, `mcp_tool`)
- `ai.skill` supports SSRF-guarded `http_api` calls with Fernet Bearer tokens, `shell=False` `cli_command` invocations constrained by `ansis_ai.cli_allowed_binaries`, and remote `ai.mcp.server` (`tools/list` sync & `tools/call`) skills.

### Conduit-Style Workspace & Pluggable Runtime (`ansis_ai_workspace`, `ansis_ai_adk`, `ai.workspace.adapter`)
- `ansis_ai_workspace.app` (OWL 2 3-pane Client Action) and global Quick-Ask Drawer (`Alt+Shift+A` w/ active-record `Viewing` chip) communicate strictly through `ai.workspace.adapter`, keeping the UI decoupled from backend runtimes.
- **`ansis_ai_adk` (`google-adk` + `litellm`)** registers `adapter_code = 'adk'` on `ai.workspace.adapter` and lets administrators switch individual bots (`res.users.agent_runtime = 'adk'`) to multi-agent `SequentialAgent` / `ParallelAgent` / `LoopAgent` topologies while reusing `OdooSessionService`, `OdooPgVectorMemoryService`, `OdooSkillTool` Needs You callbacks, and `ai.usage.log`.

### Streaming FastAPI & REST (`ansis_ai_rest`)
- Registers an OCA `fastapi.endpoint` (`data/fastapi_endpoint_data.xml`) exposing typed Pydantic request/response schemas (`routers/schemas.py`):
  - `POST /api/v1/ai/agent/chat`
  - `POST /api/v1/ai/agent/chat/stream` (SSE token streaming)
  - `POST /api/v1/ai/agent/tools/execute`
  - `GET /api/v1/ai/agent/session/{id}/history`
  - `POST /api/v1/ai/knowledge/search`
- Also mounts OCA `base_rest` services (`agent_service.py`, `knowledge_service.py`) and HTTP controllers (`controllers/main.py`).
