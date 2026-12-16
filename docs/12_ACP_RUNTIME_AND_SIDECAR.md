# Optional ACP Runtime & Sidecar Bridge (`ansis_ai_acp`)

> **Status:** Planned Architecture Specification — implementation is parked until after the Discuss-first (`ansis_ai_discuss`) build.

Provided by **`ansis_ai_acp`** (`LGPL-3`) and its companion daemon **`sidecar/ansis_acp_bridge/`**, this specification defines an optional **3rd pluggable runtime** behind `ai.workspace.adapter` alongside `native` (`ansis_ai_gemini` / OpenAI / Ollama SSE) and `adk` (`ansis_ai_adk`). It lets Odoo administrators configure bots using `SOUL.md` / `AGENTS.md` / `REFERENCE.md` and run them over the **Agent Client Protocol (ACP)** via local or containerized CLI harnesses (`agy acp`, `hermes acp`, `claude-agent-acp`, `codex-acp`, `opencode`, or custom ACP binaries).

---

## 1. Overview & Strategic Role

### Why an Optional 3rd Adapter (Not a Replacement)

`ansis_ai_gemini` and `ansis_ai_adk` run **in-process inside Odoo** and remain the default for multi-tenant ERP chat, Discuss DMs, and metered SaaS/retainer billing because they provide:

- Native `self.env(user=human_user)` ORM security enforcement on every skill call without extra RPC hops.
- Zero external daemon footprint across Odoo prefork workers.
- Exact per-message token and USD cost attribution in `ai.usage.log` + `llm.model.price`.

**`ansis_ai_acp` complements those runtimes** for power-user, developer, research, and artifact-heavy workflows where a full CLI agent harness excels (native context compaction, multi-step planning, file/script generation, and multi-CLI portability across `agy`, Hermes Agent, Claude Code, Codex, and OpenCode).

---

## 2. System Architecture & Data Flow

Production Odoo runs multi-worker prefork HTTP processes that cannot share a stateful child process's `stdin`/`stdout` pipes across turns. To keep Odoo workers stateless and cursor-safe, **`ansis_ai_acp` delegates subprocess ownership to a dedicated FastAPI/asyncio sidecar (`ansis_acp_bridge`)**:

```mermaid
flowchart LR
    UI["Odoo UI (AI Studio / Discuss / Quick-Ask)"] -->|"HTTP / SSE"| ODOO["Odoo 18 Worker (ansis_ai_acp via ai.workspace.adapter)"]
    ODOO -->|"1. Short DB cursor: build AGENTS.md, BYOK env, MCP token"| DB[("PostgreSQL + pgvector")]
    ODOO -->|"2. POST /v1/sessions/{id}/turn (SSE)"| SIDECAR["ACP Bridge Sidecar (sidecar/ansis_acp_bridge)"]
    SIDECAR -->|"3. Materialize isolated cwd + spawn stdio JSON-RPC"| ACP["ACP CLI Subprocess (agy acp / hermes acp / claude-agent-acp / codex-acp)"]
    ACP -->|"4. Streamable-HTTP JSON-RPC + Bearer MCP Token"| MCP["Odoo Per-Session MCP Bridge (/ansis_ai/acp/mcp)"]
    MCP -->|"5. self.env(user=human_uid) ACLs + ir.rule"| DB
    SIDECAR -->|"6. Tiered Permission Request"| ODOO
    ODOO -->|"7. bus.bus Needs You Card + Resume"| UI
```

### Turn Execution Lifecycle

1. **Pre-Turn Hydration (Short DB Cursor):** Odoo loads the agent's `SOUL.md`, `AGENTS.md`, `agent_system_prompt`, `REFERENCE.md`, active `Viewing` record context, attachments, and decrypted BYOK API key from `ai.user.api.key`, generates a short-lived signed MCP token, and **closes the PostgreSQL cursor** before opening the SSE stream to the sidecar.
2. **Sidecar Dispatch:** Odoo posts the turn payload to `ansis_acp_bridge` over internal HTTP/SSE. If no live ACP process exists for `(session_id)`, the sidecar materializes the isolated workspace directory and spawns the configured ACP binary with `session/new` (passing `mcpServers` pointing back to `/ansis_ai/acp/mcp`).
3. **Streaming & Tool Calls:** The sidecar translates ACP `session/update` notifications (`agent_message_chunk`, `agent_thought_chunk`, `tool_call`, `tool_call_update`, `plan`) into `ansis_ai_workspace` SSE frames (`text`, `thinking`, `tool_call`, `approval_required`, `done`).
4. **Post-Turn Persistence (Short DB Cursor):** When the turn completes, Odoo opens a fresh short cursor to persist the assistant `ai.agent.message`, sync any newly generated output files back as `ir.attachment`, and write an `ai.usage.log` record.

---

## 3. Odoo Data Model & Base Prerequisite

### Base Runtime Selection Refactor (`ansis_ai_base`)

Currently `res.users.agent_runtime` is declared in `ansis_ai_adk`. Before implementing `ansis_ai_acp`:

- Move the base `agent_runtime = fields.Selection([('native', 'Native Odoo Streamer')], ...)` field from `ansis_ai_adk` into `ansis_ai_base` (`models/res_users.py`).
- Update `ansis_ai_adk` to register `selection_add=[('adk', 'Google ADK (Multi-Model / Multi-Agent)')], ondelete={'adk': 'set default'}`.
- Register `selection_add=[('acp', 'ACP Sidecar (agy / Hermes / Claude / Codex / OpenCode)')], ondelete={'acp': 'set default'}` in `ansis_ai_acp`.

### `ansis_ai_acp` Models & Extensions

| Model | Purpose | Key Fields |
| :--- | :--- | :--- |
| **`ai.acp.profile`** | Admin-configured ACP engine profiles & CLI presets | `name`, `code`, `engine_type` (`agy`, `hermes`, `claude_code`, `codex`, `opencode`, `custom`), `command`, `args_json`, `default_model`, `provider_type` (maps to `ai.user.api.key`), `env_json`, `idle_timeout_sec`, `allow_host_cli_auth` (Boolean, default `False`), `active` |
| **`res.users` (ext)** | Per-agent ACP binding (reuses existing `agent_soul`, `agent_agents_md`, `agent_system_prompt`, `agent_reference_md`) | `agent_runtime` (`'acp'`), `acp_profile_id` (`Many2one('ai.acp.profile')`), `acp_model_override`, `acp_effort` (`none`/`low`/`medium`/`high`/`xhigh`/`max`), `acp_mode` (`accept-edits`/`auto`/`plan`), `acp_enable_odoo_mcp` (Boolean, default `True`), `acp_sync_output_attachments` (Boolean, default `True`) |
| **`ai.agent.session` (ext)** | Sidecar session tracking & workspace state | `acp_external_session_id` (Char), `acp_profile_id` (Many2one), `acp_last_mcp_jti` (Char) |
| **`ai.workspace.adapter` (ext)** | Registers `adapter_code = 'acp'` | `_get_adapter_handlers()`, `_get_agent_adapter_code()`, `_get_stream_callable()` returning `stream_acp_turn_events` |

No duplicate persona fields are introduced: `ansis_ai_acp` compiles directly from `res.users.agent_soul`, `agent_agents_md`, `agent_system_prompt`, and `agent_reference_md` on `ansis_ai_base`.

---

## 4. ACP Bridge Sidecar Daemon (`sidecar/ansis_acp_bridge/`)

### Packaging & `cstation` Compatibility

Both components live inside the `ansis-ai/ansis_ai` (`LGPL-3`) repository:

- **Odoo addon:** `/opt/PW/PW_ADDONS.18.0/ansis_ai/ansis_ai_acp/` (contains `__manifest__.py`).
- **Sidecar service:** `/opt/PW/PW_ADDONS.18.0/ansis_ai/sidecar/ansis_acp_bridge/` (FastAPI app, `Dockerfile`, `docker-compose.acp.yml`, **no `__manifest__.py`** so `cstation` sparse addon copying ignores `sidecar/` cleanly).

### Sidecar HTTP/SSE API Contract

Authenticated between Odoo and the sidecar via a shared internal bearer secret (`ansis_ai_acp.sidecar_token` stored in `ir.config_parameter` / environment variable `ACP_BRIDGE_TOKEN`):

| Endpoint | Method | Purpose |
| :--- | :--- | :--- |
| `/v1/health` | `GET` | Readiness check & detected CLI versions (`agy --version`, `claude-agent-acp`, etc.) |
| `/v1/sessions/{session_key}/turn` | `POST` | Materializes workspace files, lazily ensures ACP stdio process (`initialize` + `session/new` or `session/load`), sends `session/prompt`, and streams SSE events |
| `/v1/sessions/{session_key}/permission` | `POST` | Delivers user Needs You decision (`allow_once`, `allow_always`, `reject_once`) to a paused `session/request_permission` future |
| `/v1/sessions/{session_key}/cancel` | `POST` | Issues ACP `session/cancel` to abort an in-flight turn |
| `/v1/sessions/{session_key}` | `DELETE` | Terminates the ACP subprocess and purges the ephemeral session workspace |

### Process Pool & Idle Reaper

- **Lazy spawn:** Restored Odoo sessions do **not** spawn an ACP child process until the user sends a prompt.
- **Idle sleep:** A background asyncio reaper terminates subprocesses idle past `idle_timeout_sec` (default `1800`s) while retaining the ACP `sessionId` so the next turn reconnects via `session/load` or `session/resume`.
- **Single-tenant isolation:** The sidecar runs in its own non-root container (`ansis-acp-bridge`) without mounting Odoo's `odoo.conf`, database credentials, or `/var/lib/odoo` filestore.

---

## 5. Per-Session Odoo MCP Bridge (`/ansis_ai/acp/mcp`)

Because `agy acp` and other ACP CLIs execute outside Odoo's Python process, they have **no direct access to Odoo's ORM**. Rather than granting shell scripts `odooly` admin credentials, Odoo exposes a scoped **Streamable-HTTP JSON-RPC 2.0 MCP endpoint** at `/ansis_ai/acp/mcp`:

1. **Short-Lived Session Token:** Before starting a turn, Odoo signs an HMAC/JWT bearer token bound strictly to `(db, human_uid, agent_id, session_id, exp)` (TTL e.g. 15 minutes, refreshed per turn).
2. **`mcpServers` Injection:** The sidecar passes `{ "name": "odoo", "type": "http", "url": "<internal_odoo_url>/ansis_ai/acp/mcp", "headers": { "Authorization": "Bearer <token>" } }` into ACP `session/new`.
3. **Human Security Context:** On every `tools/list` and `tools/call`:
   - Odoo validates the token signature, expiry, and active session ownership (`session.user_id.id == human_uid`).
   - Tools exposed are strictly filtered to `agent.agent_skill_ids` (plus `odoo_knowledge_search` / `odoo_memory_search` if enabled for the bot).
   - Execution runs inside `env(user=human_uid)`, guaranteeing all Odoo ACLs, `ir.rule` record rules, and multi-company boundaries hold identically to `native` and `adk`.

---

## 6. Workspace Materialization & OS Sandbox Isolation

For each active session, the sidecar creates an **isolated ephemeral workspace directory**:

```text
/var/lib/ansis-acp/workspaces/<db_name>/<human_uid>/<session_id>/
├── AGENTS.md          # Compiled from SOUL.md + AGENTS.md + agent_system_prompt + Viewing record
├── REFERENCE.md       # Materialized from res.users.agent_reference_md (if non-empty)
├── .inbox/            # Uploaded ir.attachment files from the user's message
└── .outbox/           # Optional staging or workspace files generated by the agent
```

- **Sandbox Flag:** When launching `agy acp`, the sidecar passes `--sandbox` (plus `--add-dir` scoped **only** to that session directory) and strips Odoo infrastructure secrets from the child process environment.
- **Zero Cross-User / Host Exposure:** Session directories are isolated per `(db, human_uid, session_id)` and cleaned up on session delete/archive or TTL expiry. Neither `odoo.conf` nor Odoo's filestore is mounted in the sidecar container.
- **Output Sync (`acp_sync_output_attachments`):** After `session/prompt` finishes, the sidecar returns a manifest (or base64/streamed fetch) of newly created or modified non-system files in the workspace so Odoo attaches them to the assistant `ai.agent.message` as `ir.attachment` records.

---

## 7. Multi-ACP Engine Presets, BYOK & ToS Compliance

`ai.acp.profile` ships presets aligned with `obsidian-agent-console` and `ansis_ai`'s existing 4-provider BYOK vault (`ai.user.api.key`):

| Engine Preset | Command & Default Args | BYOK Env Var Injected | Notes |
| :--- | :--- | :--- | :--- |
| **`agy`** (Built-in) | `agy acp --sandbox` | `GEMINI_API_KEY` | Supports `--model` / `--effort` / `--mode`; logs to `~/.gemini/antigravity-cli/log/` inside container |
| **`hermes`** (Built-in) | `hermes acp` | `OPENROUTER_API_KEY` / `GEMINI_API_KEY` / `ANTHROPIC_API_KEY` / `OPENAI_API_KEY` | MIT-licensed `NousResearch/hermes-agent`; provider-agnostic with built-in Docker/cloud sandbox backends; cleanest commercial/open-core default ACP backend without third-party login ToS restrictions; consolidates the previously planned Phase 4 `hermes serve` bridge onto one ACP protocol |
| **`claude_code`** | `claude-agent-acp` | `ANTHROPIC_API_KEY` | Uses `@agentclientprotocol/claude-agent-acp` |
| **`codex`** | `codex-acp` | `OPENAI_API_KEY` | Uses `@agentclientprotocol/codex-acp` |
| **`opencode`** | `opencode acp` | `OPENAI_API_KEY` / `OLLAMA_HOST` | Supports local Ollama or OpenAI-compatible endpoints |
| **`custom`** | Admin-defined command + args | Mapped `provider_type` key | Any ACP-compliant stdio agent |

### Credential Injection & Antigravity ToS Guardrail

> **Important (ToS Compliance):** Per Google's Antigravity FAQ, using third-party software with a personal Antigravity account login violates its Terms of Service; third-party integrations should use a **Google AI Studio (`GEMINI_API_KEY`) or Gemini Enterprise key**.

Accordingly:

- By default (`allow_host_cli_auth = False`), the sidecar **requires** a resolved BYOK key from `ai.user.api.key` (or `llm.provider` company fallback when `allow_company_fallback=True`) and injects it **only into that session's child process `env`** — never writing keys to disk or mutating sidecar-global environment variables.
- `allow_host_cli_auth = True` is an explicit, admin-only opt-in reserved for local single-user development/internal testing.

---

## 8. Tiered "Needs You" Approvals & `ai.usage.log` Telemetry

### Tiered Approval Mapping

ACP approvals reuse `ai.agent.approval` (where `skill_id` is already optional and `decision_scope` supports `'once'`, `'session'`, and `'denied'`):

1. **Tier 1 — Auto-Allowed (Inside Sandbox):** Read/write operations scoped inside the session's ephemeral workspace directory (`AGENTS.md`, `.inbox/`, new output files) are auto-approved by the sidecar so routine drafting does not spam approval cards.
2. **Tier 2 — ACP Shell / External Permission (`session/request_permission`):** When an ACP CLI requests terminal execution, out-of-workspace reads, or external actions, the sidecar emits an `approval_required` SSE event and pauses the ACP JSON-RPC request. Odoo creates an `ai.agent.approval` record (`skill_id = False`), renders the inline **Needs You** card via `bus.bus`, and forwards the user's choice (`Allow once` → `allow_once`, `Allow for this chat` → `allow_always`, `Deny` → `reject_once`) to `POST /v1/sessions/{id}/permission`.
3. **Tier 3 — Odoo MCP Skill Gate:** When the ACP agent calls `/ansis_ai/acp/mcp` for an `ai.skill` marked `approval_required = True` (without an active `ai.session.skill.grant`), Odoo enforces the exact same `ai.agent.approval` gate at the MCP boundary before executing the ERP action.

### Honest `ai.usage.log` Telemetry

- When the ACP CLI returns token counts in turn completion/usage metadata, Odoo logs exact `input_tokens`, `output_tokens`, and computed `cost_usd` via `llm.model.price`.
- When an ACP CLI omits token usage (or uses subscription/unmetered billing), Odoo logs an audit row in `ai.usage.log` capturing `session_id`, `agent_id`, `user_id`, `model_name`, `duration_ms`, `res_model`, and `res_id` with `0` tokens — **never fabricating or estimating token counts**.

---

## 9. Implementation Phases & Verification Plan

Implementation is intentionally sequenced **after** the Discuss-first (`ansis_ai_discuss`) milestone:

1. **Phase A — Base Refactor (`ansis_ai_base` & `ansis_ai_adk`):** Lift `res.users.agent_runtime` into `ansis_ai_base` and verify existing Stage 1 tests remain `16/16` green.
2. **Phase B — Sidecar Daemon (`sidecar/ansis_acp_bridge/`):** Implement FastAPI HTTP/SSE ↔ ACP stdio JSON-RPC bridge, workspace materializer, idle reaper, tiered permission waiter, and `Dockerfile`. Verify with a mock ACP stdio script (`pytest`).
3. **Phase C — Odoo Addon (`ansis_ai_acp`):** Implement `ai.acp.profile`, `ai.workspace.adapter` (`'acp'`), `/ansis_ai/acp/mcp` JSON-RPC bridge, `ai.agent.approval` integration, and `ir.attachment` output sync. Verify with Odoo `TransactionCase`/`HttpCase` against a mock sidecar (Stage 1) and live `agy acp --sandbox` with `GEMINI_API_KEY` (Stage 2).
