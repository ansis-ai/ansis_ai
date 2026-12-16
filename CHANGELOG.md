# Changelog

All notable changes to the **ANSIS AI Agent Suite** are documented in this file.

## [18.0.2.2.1] - 2026-12-16 (Discuss-First UX, ACP Spec & OCA 18.0 Repo Structure)

### Added & Changed
- **Discuss-First UX (`ansis_ai_discuss` `18.0.2.0.0`, `ansis_ai_base`, `ansis_ai_workspace`):**
  - Extracted cursor-safe streaming into shared `ansis_ai_base/models/ai_stream_engine.py`.
  - Added live `bus.bus` Markdown-to-HTML streaming (`ai_discuss_runner.py`), `/ansis_ai/discuss/open_dm` & `/ansis_ai/discuss/approval/resolve` (`discuss_controller.py`), inline OWL 2 `DiscussApprovalCard` with auto-resume, 1-click **Chat in Discuss**, and 3 `ansis_ai_discuss` tests (`test_discuss_streaming.py`).
  - Refocused **AI Agents** app on configuration (**AI Virtual Agents** with explicit `list`/`form` views, **My AI Settings** self-service BYOK + `USER.md`, **AI Studio** under Operations), replaced `widget="ace"` Markdown editors with `class="font-monospace"`, and added `docs/11_USER_GUIDE_AND_API_KEYS.md`.
- **Phase 2.5 ACP Runtime & Sidecar Spec (`docs/12_ACP_RUNTIME_AND_SIDECAR.md`):**
  - Added design specification for optional `ansis_ai_acp` + FastAPI sidecar (`agy acp`, `hermes acp`, Claude Code, Codex, OpenCode), per-session `/ansis_ai/acp/mcp`, and sandboxed `AGENTS.md` workspaces.
- **OCA 18.0 Repository & Addon Standardization:**
  - Added `oca_dependencies.txt`, `requirements.txt`, `.editorconfig`, `.github/ISSUE_TEMPLATE/*`, `.github/PULL_REQUEST_TEMPLATE.md`, and `.github/workflows/ci.yml`.
  - Standardized all 7 `__manifest__.py` files (`author`, `website`, `license`, `category`, `development_status`, `maintainers`), added per-addon `pyproject.toml` (`whool`) and `readme/` fragments (`DESCRIPTION.md`, `USAGE.md`, `CONTRIBUTORS.md`), and updated root & addon `README.md` files.
- **Fixed:** Imported and called `sse_frame` (instead of undefined `_sse_frame`) on missing `session_id` in `ansis_ai_workspace/controllers/workspace_controller.py`, and cleaned unused exception variable in `ansis_ai_knowledge/models/ai_knowledge.py`.

## [18.0.2.2.0] - 2026-12-13 (Phase 1.6 — Google ADK Runtime)

### Added & Changed
- **`ansis_ai_adk` (`18.0.1.0.0`, `LGPL-3`)**:
  - Pluggable Google ADK runtime (`google-adk==2.16.1` + `litellm==1.113.4`) registered under `ai.workspace.adapter` (`adapter_code='adk'`), selectable per Virtual Agent via `res.users.agent_runtime`.
  - Multi-model routing in `adk_model_factory.py`: `OdooByokGemini` (per-user `client_kwargs={'api_key': ...}` without `os.environ` mutation) plus `LiteLlm` routing for Ollama Cloud (`https://ollama.com/v1`), local Ollama, OpenAI, Anthropic, and OpenAI-compatible gateways.
  - Multi-agent orchestration (`Single` / transfer team, `SequentialAgent`, `ParallelAgent`, `LoopAgent`) configured on `res.users` (`adk_workflow_mode`, `adk_sub_agent_ids`, `adk_max_loop_iterations`).
  - Short-lived cursor `OdooSessionService`, `pgvector`-backed `OdooPgVectorMemoryService` (`odoo_memory_search` tool), `OdooSkillTool`, `before_tool_callback` Needs You approval pause/resume, `after_model_callback` per-model `ai.usage.log` recording, and automated `TestAnsisAIAdkRuntime` suite.
- **Adapter Streaming Hook & View Inheritance Fix (`ansis_ai_base`, `ansis_ai_workspace`, `ansis_ai_gemini`)**:
  - Added `_get_agent_adapter_code()` and `_get_stream_callable()` on `ai.workspace.adapter`, dispatching non-`native` sessions cleanly from `workspace_controller._stream_turn_events()`.
  - Updated `ansis_ai_gemini/views/llm_provider_gemini_views.xml` and `ansis_ai_base/views/llm_provider_views.xml` to target `//group[@name='model_parameters']` (Odoo 18 XML selector compliance).

## [18.0.2.1.0] - 2026-12-13 (Phase 1.5)

### Added & Changed
- **Shared Multi-Provider BYOK, Cost Ledger & Pricing (`ansis_ai_base`)**:
  - Moved `crypto_utils.py`, `ai.user.api.key` (Fernet-encrypted, owner-only `ir.rule` across `gemini`, `ollama`, `openai`, `anthropic`, `generic_openai`, `hermes`), and `ai.usage.log` from `ansis_ai_gemini` into `ansis_ai_base` so every LLM provider shares unified billing attribution.
  - Added `llm.model.price` (`per_token`, `subscription`, `free_local`) with seeded rates and exact `res_model`/`res_id`, `message_id`, `session_id`, `todo_id`, `subtask_id`, and `cron_id` rollups.
  - Added Ollama Cloud (`https://ollama.com/v1`, `gemma4:31b`) and OpenAI-compatible SSE streaming (`iter_openai_sse_stream` + `stream_options={"include_usage": True}`) with zero DB cursor held during streaming.
- **`SOUL.md`, `AGENTS.md`, `USER.md`, `REFERENCE.md` & `pgvector` Semantic Memory (`ansis_ai_base`)**:
  - Added `default_agents_md` / `default_reference_md` (`ai.agent.role`) and `agent_agents_md` / `agent_reference_md` (`res.users`), auto-derived Identity header from `res.users`, and `odoo_read_agent_reference` on-demand catalog skill (preventing prompt token bloat), plus `hooks.py` (`ensure_memory_vector_table`) creating `vector(1536)` + HNSW index on `ai_agent_memory_embedding`.
  - Added `ai.agent.memory.compute_embedding()`, `semantic_search()` (pgvector cosine -> Python cosine -> keyword fallback), and `recall_for_prompt()` in `build_system_prompt()`, alongside `output_dimensionality=1536` in `ansis_ai_gemini`.
- **Extensible HTTP API, Sandboxed CLI & Remote MCP Tools (`ansis_ai_base`)**:
  - Added `http_api` (SSRF IP/domain guard, encrypted Bearer token), `cli_command` (`shell=False`, `ansis_ai.cli_allowed_binaries` allowlist), and `ai.mcp.server` (`tools/list` sync -> `mcp_tool` skills + `tools/call`).
- **Workspace UI & Controller (`ansis_ai_workspace`)**:
  - Added per-message telemetry footer pill (`model · tokens · $cost · duration`), session cost stats, multi-provider BYOK tabs (`Gemini`, `Ollama Cloud`, `OpenAI`, `Anthropic`), and `/ansis_ai/workspace/bot/persona` inspector/editor in Context Panel.

## [18.0.2.0.0] - 2026-12-13 (Phase 1)

### Added
- **`ansis_ai_gemini`** (`18.0.1.0.0`, `LGPL-3`):
  - Native Google Gemini provider (`llm.provider` `provider_type='gemini'`) using official `google-genai >= 3.8.0` Interactions API (`gemini-4-hydrogen`, `gemini-4-neon`, `gemini-4-carbon`, `gemini-3.5-flash-lite`, `gemini-embedding-2`).
  - Per-user BYOK API key vault (`ai.user.api.key`) with Fernet encryption at rest, strict owner-only `ir.rule`, masked previews, and optional company fallback key.
  - Configurable residency (`gemini_store_interactions`, default `False`), Google Search grounding citations, streaming `step.delta` thinking + text, multimodal `ir.attachment` bridge, and `ai.usage.log` cost/token telemetry.
- **`ansis_ai_workspace`** (`18.0.1.0.0`, `LGPL-3`):
  - Full-screen 3-pane Conduit-style OWL 2 Workspace (`ansis_ai_workspace.app`): left rail, Bots & Chats sidebar (pin/search/archive), live SSE streaming transcript with collapsible Thinking & Tool cards, Google Search citation pills, drag/drop/paste attachments, slash commands, Stop/Interrupt, and in-workspace BYOK settings.
  - Global Systray Quick-Ask Drawer (`Alt+Shift+A`) with auto-detected active Odoo record `Viewing` chip.
  - Inline **Needs You** approval & clarification cards (`Allow once` / `Allow for this chat` / `Deny`) backed by `ai.session.skill.grant` and `bus.bus`.
- **`ansis_ai_base` extensions**:
  - Vendor-agnostic `ai.workspace.adapter` pluggable boundary, `ai.session.skill.grant`, `chat_completion_stream()` hook, and Starter Tiered ERP Skill Pack (`odoo_record_summary`, `odoo_read_chatter`, `odoo_aggregate_kpi`, `odoo_post_chatter`, `odoo_schedule_activity`).
  - Fixed Odoo 18 `safe_eval` `json` wrapper in `ai.skill`, `activity_feedback` signature in `ai.agent.approval`, and inner `safe_eval` error propagation.

## [18.0.1.0.0] - 2026-12-03

### Added
- **Initial multi-addon repository release** (`ansis-ai/ansis_ai`, `LGPL-3`, Odoo 18.0):
  - **`ansis_ai_base`**: Virtual AI `res.users`, `ai.agent.role` / `SOUL.md` personas, `ai.skill` & `ai.skill.action` execution sandboxed to invoking human user context, `ai.agent.todo` planning, `ai.agent.subtask` delegation, `ai.agent.approval` HITL gates, `ai.agent.memory` & `ai.user.profile`, `ai.agent.cron`, and multi-provider `llm.provider` connector.
  - **`ansis_ai_knowledge`**: `ai.knowledge.chunk` collection & semantic search (`odoo_knowledge_search`) with PostgreSQL `pgvector` HNSW indexing (1536 dims) and pure-Python cosine fallback.
  - **`ansis_ai_discuss`**: Odoo Discuss 1:1 DMs, `@Agent` mentions in channels & chatter, and inline approval cards.
  - **`ansis_ai_rest`**: OCA `fastapi` SSE streaming router (`/api/v1/ai/agent/chat/stream`), OpenAPI/Swagger (`/api/v1/docs`), OCA `base_rest` services, and JSON endpoints.
- **Option A Zensical Documentation Portal** (`docs/`, `zensical.toml`, `.github/workflows/docs.yml`, and **AI Agents → Documentation** menu link).
