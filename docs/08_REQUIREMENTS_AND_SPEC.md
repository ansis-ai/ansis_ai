# Requirements & Technical Specification (`ansis_ai`)

**Status:** Phases 1, 1.5 & 1.6 Delivered & Stage-1 Verified (`18.0.2.2.0`) · Phases 2–4 Planned  
**Target Platform:** Odoo 18.0 Community Edition (`LGPL-3`, ANSIS Pte Ltd)

This document is the canonical Product Requirements Document (PRD) and architecture specification for the **ANSIS AI Agent Suite** inside Odoo 18 Community, inspired by Conduit-style multi-bot AI desktops (`hermes-conduit-desktop`) while executing natively inside Odoo with strict ERP record security, multi-provider portability, exact token/cost attribution, and PostgreSQL `pgvector` semantic memory.

---

## 1. Strategic Architecture & Modularity

The suite avoids monolithic bloat and vendor lock-in by separating concerns across **7 modular addons** in `ansis_ai`:

| Addon | Depends On | Role |
| :--- | :--- | :--- |
| **`ansis_ai_base`** | `base`, `mail`, `queue_job` | Core runtime: virtual `res.users` bots, `SOUL.md` / `AGENTS.md` / `USER.md` / `REFERENCE.md`, shared cursor-safe SSE streaming engine (`ai_stream_engine.py`), `pgvector` semantic memory (`ai.agent.memory` + `ai_agent_memory_embedding`), multi-provider BYOK vault (`ai.user.api.key`), `llm.model.price`, `ai.usage.log`, `llm.provider` OpenAI/Ollama Cloud SSE streaming, `ai.skill` (`python_method`, `server_action`, `composite`, `safe_eval`, `http_api`, `cli_command`, `mcp_tool`), `ai.mcp.server`, `ai.agent.session`, `ai.agent.todo`, `ai.agent.approval`, `ai.session.skill.grant`, and `ai.workspace.adapter`. |
| **`ansis_ai_gemini`** | `ansis_ai_base` | Google Gemini engine built strictly on the official `google-genai >= 3.8.0` SDK (`from google import genai`) and `v1` Interactions API (`client.interactions.create(..., stream=True)`), multimodal `ir.attachment` bridge, Google Search grounding, and `gemini-embedding-2` (`output_dimensionality=1536`). |
| **`ansis_ai_workspace`** | `ansis_ai_base`, `web`, `bus`, `mail` | **AI Studio** 3-pane OWL 2 workspace (`Operations → AI Studio`), standalone **My AI Settings** client action (`ansis_ai_workspace.settings` for 4-provider BYOK + self-service `USER.md`), and global Systray Quick-Ask Drawer (`Alt+Shift+A`) with active Odoo record `Viewing` chip + **Discuss** jump button. |
| **`ansis_ai_adk`** | `ansis_ai_base`, `ansis_ai_workspace` | Optional pluggable Google ADK (`google-adk`) + `LiteLlm` runtime behind `ai.workspace.adapter` (`adapter_code = 'adk'`), supporting `SequentialAgent`/`ParallelAgent`/`LoopAgent` multi-agent pipelines, `OdooSessionService`, `OdooPgVectorMemoryService`, Needs You `before_tool_callback` gate, and `after_model_callback` `ai.usage.log` telemetry. |
| **`ansis_ai_knowledge`** | `ansis_ai_base` | Knowledge collections & chunks (`ai.knowledge.chunk`) backed by `pgvector` 1536-dim HNSW indexing + pure-Python cosine fallback, async `queue_job` embeddings, and `odoo_knowledge_search`. |
| **`ansis_ai_discuss`** | `ansis_ai_base`, `mail` | Primary conversational UX inside native **Odoo Discuss**: live streaming 1:1 DMs & `@AgentName` mentions over `bus.bus` (`_bus_send_store`), inline **Needs You** OWL 2 cards in `mail.Message`, and **Chat in Discuss** buttons on AI Virtual Agents. |
| **`ansis_ai_rest`** | `ansis_ai_base`, `base_rest`, `fastapi` | OCA `fastapi` SSE streaming endpoints, OpenAPI `/api/v1/docs`, and OCA `base_rest` services. |

### Pluggable Workspace Boundary (`ai.workspace.adapter`)
All OWL 2 frontend components and HTTP endpoints communicate with bots, sessions, approvals, and context snapshots through `ai.workspace.adapter` (`adapter_code = 'native'`). This allows an external `hermes serve` host adapter (`ansis_ai_hermes_conduit`, planned for Phase 4) to swap into the exact same Conduit workspace UI without rewriting frontend components.

---

## 2. Multi-Provider LLM Strategy & Authentication

The runtime is strictly **model- and vendor-agnostic** (`llm.provider`) with first-class support for Google Gemini, Ollama Cloud, Local Ollama, OpenAI, Anthropic Claude, Generic OpenAI-compatible gateways, and Hermes Gateway.

### Supported Providers & Models

| Provider Type | Transport & API | Models / Defaults | Key Handling |
| :--- | :--- | :--- | :--- |
| **`gemini`** (`ansis_ai_gemini`) | `google-genai >= 3.8.0` `v1` Interactions API + `embed_content` | `gemini-4-hydrogen` (default), `gemini-4-neon`, `gemini-4-carbon`, `gemini-3.5-flash-lite`, `gemini-embedding-2` (`output_dimensionality=1536`) | Per-user `ai.user.api.key` or optional company fallback (`llm.provider`). Legacy `google.generativeai` and deprecated `gemini-2.5-*`/`2.0-*`/`1.5-*` models are prohibited. |
| **`ollama`** (Cloud & Local) | OpenAI-compatible `/v1/chat/completions` SSE (`stream=True`, `stream_options={"include_usage": True}`) | Ollama Cloud (`https://ollama.com/v1`, e.g. `gemma4:31b`), Local Ollama (`http://localhost:11434/v1` or `http://127.0.0.1:11434/v1`) | Ollama Cloud requires BYOK / company API key; `localhost`/`127.0.0.1` local Ollama runs without a key (`resolve_api_key(..., allow_empty=True)` returns `'ollama'`). |
| **`openai`** | OpenAI `/v1/chat/completions` SSE (`stream=True`, `stream_options={"include_usage": True}`) | GPT / OpenRouter / compatible chat & embedding models | Per-user BYOK or company fallback (`llm.provider`). |
| **`anthropic`** | Anthropic Messages API + `/embeddings` | Claude models | Per-user BYOK or company fallback (`llm.provider`). |
| **`generic_openai` / `hermes`** | OpenAI-compatible `/v1/chat/completions` SSE | Custom self-hosted or proxy models | Per-user BYOK or company fallback (`llm.provider`). |

### Google Subscription vs. Gemini API Billing Clarity
- Consumer plans (e.g., **Google AI Pro / Ultra**) cover consumer Gemini web/app surfaces and **do not** include server-to-server Gemini Developer API quota inside Odoo.
- Running agents in Odoo uses either a **Google AI Studio Gemini API key** (Free tier with strict rate limits, or Pay-As-You-Go API billing in Google Cloud/AI Studio), or an alternative provider key such as **Ollama Cloud** / **OpenAI** / **Local Ollama**.

### Gemini Residency (`gemini_store_interactions`)
- Configurable per `llm.provider`, defaulting to **`False`** (stateless: Odoo `ai.agent.message` owns full conversation history).
- When opted into `True`, consecutive turns chain `previous_interaction_id` on `ai.agent.session.external_session_ref`.

---

## 3. Exact Token & Cost Accounting Requirements

Every AI turn, skill-loop completion, session, task checklist item, and linked business record is tracked uniformly regardless of provider:

- **Pricing Table (`llm.model.price`):**
  - Supports exact `(provider_type, model_name)` matching and fallback `model_name` matching across three billing modes:
    - `per_token`: computes USD cost from `input_cost_per_1m`, `cached_input_cost_per_1m`, and `output_cost_per_1m` (including reasoning/thought output tokens).
    - `subscription`: records full `input_tokens`, `output_tokens`, `thought_tokens`, and `total_tokens`, while reporting `$0.00` marginal API cost (e.g., flat-rate Ollama Cloud Pro/Max subscriptions).
    - `free_local`: records full token counts at `$0.00` cost (e.g., local Ollama/vLLM).
- **Attribution Ledger (`ai.usage.log`):**
  - Logs `user_id`, `agent_id`, `provider_id`, `provider_type`, `billing_mode`, `model_name`, `input_tokens`, `cached_input_tokens`, `output_tokens`, `thought_tokens`, `total_tokens`, `estimated_cost_usd`, and `duration_ms`.
  - Links directly to `session_id`, `message_id`, `todo_id`, `subtask_id`, `cron_id`, and the Odoo context record (`res_model`, `res_id`).
- **Stream Usage Capture:**
  - OpenAI-compatible & Ollama Cloud streams send `stream_options={"include_usage": True}` (and automatically retry without `stream_options` if a legacy proxy returns HTTP `400`).
- **UI Rollups:**
  - Every `ai.agent.message` stores `input_tokens`, `output_tokens`, `thought_tokens`, `estimated_cost_usd`, `duration_ms`, and `model_name`, rendered as a compact footer pill (`model · X tok · $0.0000 · Xs`).
  - `ai.agent.session` and `ai.agent.todo` expose computed `total_tokens_used` and `total_cost_usd` rollups, plus backend List / Pivot / Graph views on `ai.usage.log`.

---

## 4. Persona (`SOUL.md` + `AGENTS.md` + `USER.md` + `REFERENCE.md`) & `pgvector` Memory

Agents receive a structured, deterministic system prompt assembled by `res.users.build_system_prompt()` without wasting tokens on bulky reference docs:

1. **Auto-Derived Identity + `SOUL.md` (`agent_soul` / `ai.agent.role.default_soul`):** Auto-generates an Identity header from `res.users` (`name`, `agent_role_id`, `company_id`) so identity never drifts out of sync, followed by short personality/voice guidance (`SOUL.md`).
2. **`AGENTS.md` Operating Rules (`agent_agents_md` / `ai.agent.role.default_agents_md`):** Hard operational guardrails, approval policies, escalation rules, and tool discipline.
3. **Role Operational Instructions (`system_prompt`):** Domain-specific instructions from `ai.agent.role`.
4. **`USER.md` Context (`ai.user.profile.user_markdown`):** Per-user Markdown textbox editable both in backend and self-service **Workspace → Settings → My User Context (`USER.md`)** (role, preferred currency, timezone, style).
5. **Optional On-Demand `REFERENCE.md` (`agent_reference_md` / `default_reference_md`):** Long domain catalogs, model mappings, or SOP references edited as Markdown in Odoo/Workspace, **never auto-injected** into every prompt; only a 1-line pointer is included so the agent fetches matching sections via `odoo_read_agent_reference` on demand.
6. **User Memories & Semantic Recall (`ai.agent.memory`):**
   - Stores typed memories (`fact`, `preference`, `decision`, `policy`, `episode`) with `importance` (`1–10`) and `embedding_status`.
   - `hooks.py` (`post_init_hook` + `ensure_memory_vector_table` using safe `cr.savepoint()`) creates `ai_agent_memory_embedding` with `embedding vector(1536)` and an HNSW `vector_cosine_ops` index.
   - `semantic_search()` uses native PostgreSQL `pgvector` `<=>` cosine distance when available, falling back seamlessly to pure-Python cosine similarity over `embedding_json` and then keyword `ilike` search.
   - `recall_for_prompt()` merges high-importance pinned facts with top `pgvector` semantic matches for the current user prompt.
6. **Active Session Todos (`ai.agent.todo`):** Current pending/in-progress tasks for continuity.

---

## 5. Extensible Tooling & Tiered ERP Skill Pack

All agent capabilities are modeled as `ai.skill` records executed inside the invoking human user's permissions (`self.env(user=human_user)`):

| Execution Type (`skill_type`) | Mechanism & Safeguards |
| :--- | :--- |
| **`python_method`** | Calls whitelisted model methods on ERP records under `human_user` ACLs/record rules. |
| **`server_action`** | Triggers existing `ir.actions.server` workflows under `human_user`. |
| **`composite`** | Chains ordered `ai.skill.action` steps (`create`, `write`, `method`, `search`). |
| **`safe_eval`** | Executes constrained Odoo `safe_eval` snippets (with `json` wrapper and clean inner error propagation). |
| **`http_api`** | Calls external REST APIs with URL/body `{param}` templating, Fernet-encrypted Bearer tokens (`encrypted_http_token`), optional domain allowlist (`http_allowed_domains`), and **SSRF protection** blocking `localhost`/private/loopback/link-local/metadata IPs unless `http_allow_private_network=True`. |
| **`cli_command`** | Executes OS commands with **`shell=False`** (strict `argv` list), regex-validated bare executable names against `ir.config_parameter` **`ansis_ai.cli_allowed_binaries`** (default: `git,jq,python3,curl,ls,cat,rg`), and `approval_required=True` by default. |
| **`mcp_tool`** | Invokes tools synchronized from remote **`ai.mcp.server`** endpoints (`tools/list` sync + JSON-RPC `tools/call`), supporting Fernet-encrypted Bearer tokens and defaulting synced tools to `approval_required=True`. |

### Starter Tiered ERP Skill Pack (`ai_starter_erp_skills.xml`)
- **Tier 1 (Read-Only, Auto-Run):** `odoo_record_summary`, `odoo_read_chatter`, `odoo_aggregate_kpi`, `odoo_read_agent_reference`, plus `odoo_manage_memory`.
- **Tier 2 (Write / Mutation, Approval-Gated):** `odoo_post_chatter`, `odoo_schedule_activity`, `odoo_create_record`, `odoo_write_record`.

---

## 6. Discuss-First UX, AI Studio Workspace & Security

- **Configuration-First `AI Agents` App (`ansis_ai_base` + `ansis_ai_workspace`):**
  - Managers land directly on **AI Virtual Agents** (`res.users` configuration with **Chat in Discuss** triggers); users access **My AI Settings** (`ansis_ai_workspace.settings`: 4-provider BYOK keys + `USER.md` Markdown editor).
  - The full **3-Pane AI Studio Workspace** (`ansis_ai_workspace.app`) remains accessible under **AI Agents → Operations → AI Studio** for session files, cost/token rollups, and persona editing.
- **Native Odoo Discuss Streaming & Inline Needs You (`ansis_ai_discuss`):**
  - Shared `ai_stream_engine.py` streams live replies into 1:1 DMs and `@mention` threads via short-lived cursors + `_bus_send_store`.
  - Gated skills render inline OWL 2 **DiscussApprovalCard** (`Approve Once`, `Allow for Session`, `Deny`, or clarification answers) inside `mail.Message` and automatically resume the turn upon resolution.
- **Global Systray Quick-Ask Drawer (`Alt+Shift+A`):**
  - Accessible from anywhere in Odoo; automatically reads the active Form/List view's `res_model` and `res_id` into a removable `Viewing` context chip, with quick buttons to jump into **Discuss** or **AI Studio Workspace**.
- **Short-Lived Cursor SSE Streaming:**
  - `/ansis_ai/workspace/stream` opens short-lived `registry.cursor()` transactions per DB step (`with_env`), committing and releasing the PostgreSQL connection **before** streaming external Gemini or OpenAI/Ollama Cloud HTTP responses so the PostgreSQL worker pool is never starved.
- **Fernet Multi-Provider BYOK Isolation:**
  - `ai.user.api.key` encrypts keys using Fernet (`ansis_ai.encryption_key` in `ir.config_parameter`) and enforces owner-only `ir.rule` (`user_id == user.id`); plaintext keys are never returned to the browser.
- **Inline Needs You Approval Gates:**
  - When a skill sets `approval_required=True`, the turn pauses cleanly, renders an inline card in the transcript (plus `bus.bus` push alert), and lets the human choose:
    - **Allow once** (`decision_scope='once'`)
    - **Allow for this chat** (`decision_scope='session'` recorded in `ai.session.skill.grant`)
    - **Deny** (`decision_scope='denied'`)
  - Approving `once` or `session` executes the tool under `human_user` and resumes the streaming turn seamlessly.

---

## 7. Two-Stage Testing & Delivery Roadmap

### Testing Policy
1. **Stage 1 — Local Automated Verification (`PW.18.0` + `LOCAL_DB` `pgvector/pgvector:pg18`):** All changes must pass mocked `TransactionCase` and `HttpCase` suites (`--test-tags /ansis_ai_base,/ansis_ai_gemini,/ansis_ai_workspace`) with `0 failed, 0 error(s)`, zero symlinks, and zero Odoo 18 anti-patterns before any shared-server deploy.
2. **Stage 2 — Staging UAT (`SG01_DEV8_SG01DB`) & Git Release:** Explicitly approved by the operator after Stage 1 passes; live interactive verification with real API keys behind Nginx/Traefik (`X-Accel-Buffering: no`).

### Delivery Phases

| Phase | Milestone | Status |
| :--- | :--- | :--- |
| **Phase 1** (`v18.0.2.0.0`) | `ansis_ai_gemini` Interactions API + `ansis_ai_workspace` 3-pane OWL 2 app, Systray Quick-Ask Drawer (`Alt+Shift+A`), Starter Tiered ERP Skill Pack, Inline Needs You approvals, `ai.workspace.adapter` | **DONE (Stage 1 Verified)** |
| **Phase 1.5** (`v18.0.2.1.0`) | Shared BYOK & `llm.model.price`/`ai.usage.log` attribution ledger, Ollama Cloud `/v1` SSE streaming, `SOUL.md` + `AGENTS.md` prompt stack, `pgvector` 1536-dim HNSW `ai.agent.memory`, SSRF-guarded `http_api` + `shell=False` `cli_command` + remote `ai.mcp.server`, and UI pills/tabs/inspector | **DONE (Stage 1 Verified)** |
| **Phase 1.6** (`v18.0.2.2.0`) | Optional pluggable Google ADK runtime (`ansis_ai_adk`: `google-adk` + `LiteLlm` multi-model routing, `Sequential`/`Parallel`/`Loop` pipelines, `OdooSessionService`, `OdooPgVectorMemoryService`, Needs You callback gate, `ai.usage.log` attribution) | **DONE (Stage 1 Verified)** |
| **Phase 2** (`v18.0.2.3.0`) | Dedicated Needs You hub view, `ai.agent.todo` Kanban board (+ optional `project.task` promotion), `ai.agent.cron` UI, Right-Panel RAG & Quota Inspector | Planned |
| **Phase 3** (`v18.0.3.0.0`) | Pulse morning/event briefings (`ai.pulse.card`), Artifacts drawer, sandboxed Live Pages (`ai.live.page`), Multi-Bot Group Rooms (`ai.agent.room`) | Planned |
| **Phase 4** (`v18.0.4.0.0`) | Gemini Live API bidirectional Voice mode (ephemeral tokens), advanced MCP auth/SSE streaming, and optional `ansis_ai_hermes_conduit` adapter for external `hermes serve` hosts | Planned |
