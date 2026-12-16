# Product & Engineering Roadmap: ANSIS AI Agent Suite

This roadmap tracks delivered capabilities (`18.0.1.0.0`) and planned evolution for **`ansis_ai`** on Odoo 18.0 Community Edition (`LGPL-3`).

---

## Release Horizons

| Horizon | Target Scope | Status |
| :--- | :--- | :--- |
| **v18.0.1.0.0** | 4-addon Hermes Virtual User suite (`base`, `knowledge` pgvector RAG, `discuss` `@mentions`, `rest` FastAPI SSE) + Zensical Option A docs | **DONE** |
| **v18.0.2.0.0 (Phase 1)** | `ansis_ai_gemini` (`google-genai` Interactions API, BYOK Fernet vault, multimodal, Google Search grounding, `gemini-embedding-2`, usage logs) + `ansis_ai_workspace` (3-pane Conduit OWL 2 workspace, SSE streaming, Systray Quick-Ask Drawer w/ `Viewing` chip, inline Needs You approvals, `ai.workspace.adapter` boundary) + automated `TransactionCase`/`HttpCase` suite | **DONE (Stage 1 Verified)** |
| **v18.0.2.1.0 (Phase 1.5)** | Multi-provider BYOK & pricing (`ai.user.api.key`, `llm.model.price`, `ai.usage.log` shared in `ansis_ai_base`), Ollama Cloud (`/v1/chat/completions` SSE + `stream_options.include_usage`), per-message/task/record cost tracking & bubble pills, `SOUL.md` + `AGENTS.md` prompt stack, `pgvector` 1536-dim HNSW semantic memory (`ai_agent_memory_embedding`), SSRF-guarded `http_api` / `shell=False` `cli_command` / remote `ai.mcp.server` (`tools/list`, `tools/call`), and `ansis_ai_base` tests | **DONE (Stage 1 Verified)** |
| **v18.0.2.2.0 (Phase 1.6)** | Optional pluggable Google ADK runtime (`ansis_ai_adk`: `google-adk` + `LiteLlm` multi-model routing for Gemini BYOK / Ollama Cloud / local Ollama / OpenAI / Anthropic, `SequentialAgent` / `ParallelAgent` / `LoopAgent` multi-agent pipelines, `OdooSessionService`, `OdooPgVectorMemoryService`, `before_tool_callback` Needs You gate, `after_model_callback` `ai.usage.log` telemetry, and `ansis_ai_adk` tests) | **DONE (Stage 1 Verified)** |
| **v18.0.2.2.x (Discuss-First UX)** | Discuss-first UX (`ansis_ai_discuss` `18.0.2.0.0`): shared cursor-safe `ai_stream_engine.py`, live `bus.bus` Markdown streaming in Discuss 1:1 DMs & `@mentions`, inline OWL 2 `DiscussApprovalCard` + auto-resume, config-first **AI Agents** app (`AI Virtual Agents` explicit `list`/`form` views & `font-monospace` Markdown editors, **My AI Settings**, **AI Studio** under Operations), 1-click **Chat in Discuss**, `docs/11_USER_GUIDE_AND_API_KEYS.md`, and 3 `ansis_ai_discuss` tests *(note: `ai.usage.log` records Discuss turns; optional inline per-message cost footers inside Discuss bubbles remain a follow-up)* | **CODE COMPLETE — Pending Local 19/19 Re-Test & Browser UAT** |
| **v18.0.2.3.0 (Phase 2)** | Needs You hub, `ai.agent.todo` Kanban board (+ optional `project.task` promotion), `ai.agent.cron` UI, Right-Panel Inspector (`SOUL.md`/`USER.md`/memory/RAG/quotas) | Planned |
| **v18.0.2.4.0 (Phase 2.5 — ACP Runtime)** | Optional 3rd runtime adapter (`ansis_ai_acp`) + standalone FastAPI ACP Sidecar (`sidecar/ansis_acp_bridge/` for `agy acp`, `hermes acp`, `claude-agent-acp`, `codex-acp`, `opencode`), per-session Odoo MCP bridge (`self.env(user=human_uid)`), sandboxed per-`(user, session)` `AGENTS.md` workspaces, BYOK env injection & tiered Needs You approvals — see [ACP Runtime & Sidecar Spec](docs/12_ACP_RUNTIME_AND_SIDECAR.md) | Planned (Spec Approved — after Discuss-first UAT) |
| **v18.0.3.0.0 (Phase 3)** | Pulse briefings (`ai.pulse.card`), Artifacts drawer, sandboxed Live Pages (`ai.live.page`), Multi-Bot Group Rooms (`ai.agent.room`) | Planned |
| **v18.0.4.0.0 (Phase 4)** | Gemini Live Voice mode (ephemeral tokens) and advanced MCP OAuth/SSE streaming (external Hermes integration consolidated into Phase 2.5 `ansis_ai_acp` via `hermes acp`, with optional direct `hermes serve` telemetry/admin sync if needed) | Planned |
| **v20.0.1.0.0** | Forward-port to `20.0` integrating with Odoo 20 native MCP & `mail_tracking` | Planned |

---

## Delivered in v18.0.2.0.0 & v18.0.2.1.0 (Phases 1 & 1.5 — Stage 1 Verified)

- **`ansis_ai_gemini`:** Official `google-genai >= 3.8.0` `v1` Interactions API (`gemini-4-hydrogen`, `gemini-4-neon`, `gemini-4-carbon`, `gemini-3.5-flash-lite`, `gemini-embedding-2` w/ `output_dimensionality=1536`), configurable `gemini_store_interactions` (default `False`), Google Search grounding citations, streaming `step.delta` thoughts + text, multimodal `ir.attachment` bridge.
- **`ansis_ai_workspace`:** Conduit-style 3-pane OWL 2 Workspace (`ansis_ai_workspace.app`), global Systray Quick-Ask Drawer (`Alt+Shift+A`) with active-record `Viewing` chip, cursor-safe hybrid SSE + `bus.bus`, inline Needs You cards (`Allow once` / `Allow for this chat` / `Deny`), per-message cost/token pills, 4-provider BYOK tabs, and `SOUL.md`/`AGENTS.md` + Tools inspector.
- **`ansis_ai_base` Extensions:** Shared Fernet BYOK (`ai.user.api.key`), `llm.model.price` (`per_token`, `subscription`, `free_local`), full-attribution `ai.usage.log` (message, session, todo, record), Ollama Cloud (`/v1/chat/completions` SSE w/ `stream_options.include_usage`), `AGENTS.md` prompt layer, `pgvector` 1536-dim HNSW semantic memory (`ai_agent_memory_embedding`), SSRF-guarded `http_api`, `shell=False` allowlisted `cli_command`, remote `ai.mcp.server` (`tools/list`, `tools/call`), Starter Tiered ERP Skill Pack, and `ai.workspace.adapter` boundary.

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
