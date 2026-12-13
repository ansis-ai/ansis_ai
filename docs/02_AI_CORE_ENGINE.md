# Core Engine (Agents, Memory, Pricing & Extensible Tools)

Provided by **`ansis_ai_base`**, the core engine gives autonomous agents native Odoo user identities, `SOUL.md` & `AGENTS.md` personas, PostgreSQL `pgvector` semantic memory, multi-provider BYOK & streaming, exact token/cost accounting, structured planning, and extensible HTTP/CLI/MCP tools.

---

## 1. Virtual AI Users, `SOUL.md`, `AGENTS.md`, `USER.md` & `REFERENCE.md` (`res.users`, `ai.agent.role`, `ai.user.profile`)

- **Virtual Users:** Agents live as dedicated `res.users` records assigned to `ansis_ai_base.group_ai_agent`, with identity metadata (Name, Role, Company) synthesized automatically so there is no separate drift-prone identity file.
- **Three Bot Markdown Layers:** `ai.agent.role` and `res.users` separate **personality (`SOUL.md`)**, **operating rules (`AGENTS.md`)**, and **optional long catalogs (`REFERENCE.md` via `agent_reference_md` / `default_reference_md`, fetched on demand via `odoo_read_agent_reference`)**.
- **User Profiles (`ai.user.profile`):** Stores `USER.md` (`user_markdown`) context editable per human collaborator inside Odoo & Workspace Settings so agents tailor tone, currency defaults, and working preferences.
- **System Prompt Stack (`build_system_prompt`):** Assembles auto-derived identity + `SOUL.md`, `AGENTS.md` (+ 1-line `REFERENCE.md` pointer if non-empty), Role Operational Instructions, `USER.md`, top pinned + `pgvector` semantically recalled memories, and active session todos.

---

## 2. Extensible Dynamic Skills & Remote MCP (`ai.skill`, `ai.mcp.server`)

- **7 Supported Execution Types (`skill_type`):**
  - `python_method`, `server_action`, `composite`, `safe_eval` (internal Odoo capabilities + Starter Tiered ERP Skill Pack in `ai_starter_erp_skills.xml`)
  - `http_api`: external REST APIs with `{param}` templating, Fernet Bearer tokens, domain allowlist, and SSRF protection
  - `cli_command`: sandboxed OS executables (`shell=False`, regex-validated against `ansis_ai.cli_allowed_binaries`)
  - `mcp_tool`: remote **`ai.mcp.server`** tools synced via `tools/list` (`action_sync_tools`) and invoked via JSON-RPC `tools/call`
- When invoked during a turn, ERP skills execute inside **`self.env(user=human_user)`**—so an agent can never read or mutate Odoo records outside the requesting human user's permissions.

---

## 3. Multi-Provider Connectors, BYOK & Exact Cost Ledger

- **Providers (`llm.provider`):** Abstracts `gemini` (implemented in `ansis_ai_gemini`), `ollama` (including pre-seeded Ollama Cloud `https://ollama.com/v1` `gemma4:31b` and keyless local `localhost`/`127.0.0.1`), `openai`, `anthropic`, `generic_openai`, and `hermes`.
- **Stateless SSE Streaming:** `iter_openai_sse_stream()` streams `/chat/completions` (`stream=True`, `stream_options={"include_usage": True}`) outside DB cursors.
- **Shared Fernet BYOK Vault (`ai.user.api.key`):** Stores per-user encrypted API keys across providers with strict owner-only `ir.rule` (`rule_ai_user_api_key_owner_only`) and optional company fallback.
- **Pricing & Usage Ledger (`llm.model.price`, `ai.usage.log`):** Calculates `per_token`, `subscription`, and `free_local` USD costs and attributes tokens/costs/latency directly to `message_id`, `session_id`, `todo_id`, `subtask_id`, `cron_id`, and business record (`res_model`, `res_id`).

---

## 4. Long-Term `pgvector` Semantic Memory, Planning & Workspace Adapter

- **Semantic Agent Memory (`ai.agent.memory` + `hooks.py`):** Provisions `ai_agent_memory_embedding` (`vector(1536)` + HNSW `vector_cosine_ops`) using `cr.savepoint()`, with automatic pure-Python cosine and keyword fallbacks.
- **Sessions, Planning & Sub-Agents (`ai.agent.session`, `ai.agent.message`, `ai.agent.todo`, `ai.agent.subtask`):** Track per-message token/cost metrics, checklist plans, and child sub-agent tasks.
- **Workspace Adapter Boundary (`ai.workspace.adapter`) & Session Grants (`ai.session.skill.grant`):** Pluggable backend contract for Conduit UI workspaces and `Allow for this chat` approval scopes.
- **Scheduled Jobs (`ai.agent.cron`):** Recurring autonomous agent runs triggered on standard Odoo cron intervals.
