# Conduit Workspace, Providers & Cost Tracking Guide

This guide explains how administrators configure LLM providers, pricing rules, personas, and tools, and how everyday Odoo users work with AI Virtual Agents in the **Conduit Workspace** and **Quick-Ask Drawer**.

---

## 1. Using Odoo Discuss, AI Studio & Quick-Ask

### Opening Chat, AI Studio, or Quick-Ask
- Open **AI Agents** to manage **AI Virtual Agents** and click **Chat in Discuss** on any bot to start a streaming 1:1 DM thread ([Discuss & Chatter Guide](04_DISCUSS_AND_CHATTER.md)), OR
- Open **AI Agents → Operations → AI Studio** for the 3-pane workspace with session files and persona inspector, OR
- Press **`Alt+Shift+A`** (or click the **AI** icon in the top-right systray) from any Odoo screen to open the **Quick-Ask Drawer** (with one-click **Discuss** and **Workspace** buttons in the header).

### Context-Aware `Viewing` Chip
When you trigger Quick-Ask while viewing a Customer, Sales Order, Invoice, or Task, Odoo automatically attaches a **`Viewing: <Record Name>`** chip. The agent immediately knows which record (`res_model`, `res_id`) and fields you are looking at, and any token usage logs for that turn are attributed back to that record.

### Inline Needs You Approvals
Read-only tools (`odoo_record_summary`, `odoo_read_chatter`, `odoo_aggregate_kpi`) execute automatically within **your** Odoo access rights. Write, CLI, and external MCP tools pause and present an inline **Needs You** card inside both **Odoo Discuss** and **AI Studio**:
- **Allow once / Approve Once:** Runs this specific action and resumes the agent's reply.
- **Allow for this chat / Allow for Session:** Grants permission for this tool in the current session only (`ai.session.skill.grant`).
- **Deny:** Cancels the tool call cleanly so the agent adjusts its response.

---

## 2. Managing Personal API Keys (Multi-Provider BYOK)

Each user can supply their own encrypted API keys inside **AI Agents → My AI Settings** (or the **Settings** rail inside **AI Studio**) without administrator intervention. Need a key first? See [User Guide & API Key Setup](11_USER_GUIDE_AND_API_KEYS.md#2-how-to-get-an-api-key).

1. Select the provider pill: **Google Gemini**, **Ollama Cloud**, **OpenAI**, or **Anthropic Claude**.
2. Paste your personal API key (`AIza...`, `ollama_...`, `sk-...`, or `sk-ant-...`) and click **Save Key**.
3. Click **Test Connection** to verify connectivity live against the provider API.
4. Your key is stored Fernet-encrypted in `ai.user.api.key` with strict owner-only access rules (`rule_ai_user_api_key_owner_only`). **Keys are never sent back to browser JavaScript.**

If an administrator enables **Allow Company Fallback Key** on a `llm.provider`, users without a personal key automatically fall back to the company-configured key. Local Ollama (`http://localhost:11434/v1` or `http://127.0.0.1:11434/v1`) requires no key at all.

---

## 3. Configuring LLM Providers & Ollama Cloud (`llm.provider`)

Navigate to **AI Agents → Configuration → LLM Providers**:

### Option A: Google Gemini (`provider_type = 'gemini'`)
- Uses the official `google-genai >= 3.8.0` SDK and `v1` Interactions API.
- Default chat model: `gemini-4-hydrogen` (alternatives: `gemini-4-neon`, `gemini-4-carbon`, `gemini-3.5-flash-lite`).
- Default embedding model: `gemini-embedding-2` (configured at `1536` dimensions to align with `pgvector` HNSW tables).
- Optional toggles: **Google Search Grounding** (`gemini_enable_search`) and **Store Interactions Statefully** (`gemini_store_interactions`, default `False` so Odoo owns full history).

### Option B: Ollama Cloud (`provider_type = 'ollama'`)
- A pre-seeded inactive template (`Ollama Cloud (ollama.com)`) points to `https://ollama.com/v1` with model `gemma4:31b`.
- Enable `Active`, paste a company API key (or let users add personal Ollama Cloud keys in Workspace BYOK Settings), and assign the provider to your bot.
- Streams real-time tokens, reasoning traces (`reasoning_content`), tool calls, and exact end-of-stream token usage via `stream_options={"include_usage": True}`.

### Option C: Local Ollama / OpenAI / Anthropic / Hermes Gateway
- Point `API Base` to your local Ollama daemon (`http://127.0.0.1:11434/v1`), OpenAI (`https://api.openai.com/v1`), Anthropic, or compatible proxy.

---

## 4. Token Usage & Cost Attribution (`llm.model.price` & `ai.usage.log`)

Navigate to **AI Agents → Configuration → Model Pricing & Billing Modes** to control how costs are calculated per provider and model:

| Billing Mode | Behavior | Typical Use Case |
| :--- | :--- | :--- |
| **`per_token`** | Multiplies `input_tokens`, `cached_input_tokens`, and `output_tokens` + `thought_tokens` against `/ 1M` rates. | Pay-as-you-go API keys (Gemini, OpenAI, Anthropic). |
| **`subscription`** | Logs exact token counts while recording `$0.00` marginal API cost. | Flat-fee subscriptions (e.g., Ollama Cloud Pro/Max). |
| **`free_local`** | Logs exact token counts at `$0.00`. | Self-hosted local Ollama / vLLM instances. |

### Viewing Cost Breakdowns
- **Per-Message Pill:** Each assistant reply in the Workspace displays `<model> · <tokens> tok · $<cost> · <latency>s`.
- **Context Panel Session Stats:** Displays session totals (`total_tokens_used` and `total_cost_usd`).
- **Usage Telemetry Ledger:** Open **AI Agents → Reporting / Usage Logs** (`ai.usage.log`) for List, Pivot, and Graph views grouped by user, bot, model, provider, session, task (`todo_id`), or Odoo record (`res_model` / `res_id`).

---

## 5. Customizing `SOUL.md`, `AGENTS.md`, `USER.md`, `REFERENCE.md`, Memories & Tools

### Editing Bot Persona (`SOUL.md`, `AGENTS.md` & On-Demand `REFERENCE.md`)
- **In Workspace UI:** Open the right **Context Panel → Persona & Tools → Inspect**. Any user can view the bot's auto-derived Identity (`Name · Role · Company`), `SOUL.md`, `AGENTS.md`, `REFERENCE.md`, and enabled skills; users in `AI Agent System / Administrator` can edit and save all three Markdown boxes live.
- **In Backend Form:** Edit Role defaults on `ai.agent.role` (`default_soul`, `default_agents_md`, `default_reference_md`) or bot overrides on Virtual AI `res.users` (`agent_soul`, `agent_agents_md`, `agent_reference_md`).
- **Why `REFERENCE.md` is On-Demand:** Unlike `SOUL.md` and `AGENTS.md` (short, always injected), `REFERENCE.md` is never dumped into every message. When non-empty, the agent receives a 1-line pointer and calls **`odoo_read_agent_reference`** only when it needs specific catalog sections.

### Editing Your Own `USER.md` (Self-Service)
Open **AI Agents → My AI Settings → My User Context (`USER.md`)** (or the **Settings** rail inside **AI Studio**) to edit your own preferred language and Markdown profile (role, currency, reporting style, rules for assistants). Changes take effect immediately on your next message.

### Semantic Long-Term Memory (`pgvector`)
When agents or users store facts via `odoo_manage_memory` or **AI Agents → Memory**, `ai.agent.memory` automatically generates `1536`-dimension vectors and indexes them in PostgreSQL (`ai_agent_memory_embedding` HNSW index) for automatic semantic recall during future conversations.

### Adding HTTP APIs, CLI Commands & Remote MCP Servers
Open **AI Agents → Configuration → Agent Skills** (or **MCP Servers**):
- **HTTP API (`http_api`):** Configure HTTP method, URL template (`https://api.example.com/v1/item/{id}`), optional Fernet Bearer token, and domain allowlist. Private/localhost IPs remain blocked by SSRF guards unless explicitly opted in.
- **Sandboxed CLI (`cli_command`):** Provide a bare binary name (must appear in `ir.config_parameter` `ansis_ai.cli_allowed_binaries`) and a JSON `argv` list (`["status", "--short"]`). Commands execute with `shell=False` and require Needs You approval by default.
- **Remote MCP (`ai.mcp.server`):** Register a remote MCP JSON-RPC/SSE URL + optional Bearer token, then click **Sync MCP Tools** to import remote tools (`tools/list`) as governable `ai.skill` records (`approval_required=True` by default).
