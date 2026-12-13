# Google ADK Runtime & Multi-Agent Orchestration (`ansis_ai_adk`)

Provided by **`ansis_ai_adk`** (`Phase 1.6`, `18.0.2.2.0`), this addon integrates **Google Agent Development Kit (`google-adk`)** and **`litellm`** behind the vendor-agnostic `ai.workspace.adapter` contract.

---

## 1. Prerequisites & Installation

- **Python Packages:** `google-adk` (tested on `2.16.1`) and `litellm`.
- **Odoo Dependencies:** `ansis_ai_base`, `ansis_ai_workspace`.

```bash
odoo -c /path/to/odoo.conf -d <db_name> -i ansis_ai_adk --stop-after-init
```

---

## 2. Switching a Bot to Google ADK (`res.users`)

Every AI Virtual Agent retains its `SOUL.md`, `AGENTS.md`, `REFERENCE.md`, assigned `ai.skill` tools, and Conduit Workspace UI. To enable ADK on any bot:

1. Open **AI Agents → Configuration → AI Virtual Agents** and select a bot.
2. Set **Agent Runtime Engine (`agent_runtime`)** to **`Google ADK (Multi-Model / Multi-Agent)`** (`'adk'`).
3. Configure the **Google ADK Orchestration** notebook tab:
   - **`adk_workflow_mode`:**
     - `single`: Single `LlmAgent` (or automatic sub-agent delegation if sub-agents are linked)
     - `sequential`: `SequentialAgent` pipeline executing child specialists in order
     - `parallel`: `ParallelAgent` fan-out across independent specialists
     - `loop`: `LoopAgent` iterative refinement (bounded by `adk_max_loop_iterations`, default `3`)
   - **`adk_enable_memory_tool`:** Exposes `odoo_memory_search` backed by `OdooPgVectorMemoryService` (`pgvector` `ai.agent.memory`).
   - **`adk_sub_agent_ids`:** Assign specialist `res.users` bots—each sub-agent can use its own `llm.provider`, model, `SOUL.md`, `AGENTS.md`, and scoped skills.

---

## 3. Multi-Model Routing & BYOK Safety (`adk_model_factory.py`)

`build_adk_model()` instantiates an isolated `BaseLlm` per agent without ever mutating process-wide environment variables:
- **`gemini`:** Returns `OdooByokGemini(Gemini)` passing decrypted per-user (or company fallback) BYOK keys via `client_kwargs={'api_key': ...}`.
- **`ollama` (Cloud & Local) / `openai` / `anthropic` / `generic_openai` / `hermes`:** Routes through `LiteLlm` with normalized base URLs (e.g., Ollama Cloud `https://ollama.com/v1` `gemma4:31b`, or keyless local `http://localhost:11434/v1`).

---

## 4. Cursor-Safe Sessions, Needs You & Cost Telemetry

- **Short-Lived DB Cursors (`OdooSessionService`):** Hydrates `ai.agent.message` history before ADK `Runner.run_async()` starts, releasing PostgreSQL connections across async LLM waits (`stream_adk_turn_events`).
- **Human-in-the-Loop Governance (`OdooSkillTool` + callbacks):** Preserves tier-2 Needs You pauses (`Allow once`, `Allow for this chat`, `Deny`) via `before_tool_callback` inside the invoking `human_user` context.
- **Unified Cost Ledger (`after_model_callback`):** Strips LiteLLM provider prefixes (`strip_litellm_prefix`) so `llm.model.price` and `ai.usage.log` attribute exact tokens, USD cost, latency, and active records identically across native and ADK runtimes.
