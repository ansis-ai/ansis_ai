# Getting Started

This guide covers prerequisites, required OCA dependencies, PostgreSQL extensions, and installation for **`ansis_ai`**.

---

## 1. Prerequisites

### Required OCA Addons (Odoo 18.0)
Ensure the following OCA modules are present on your `addons_path`:

- `queue_job` (`OCA/queue`) — required by `ansis_ai_base`
- `fastapi`, `base_rest`, `base_rest_pydantic`, `extendable_fastapi`, `extendable` (`OCA/rest-framework`) — required by `ansis_ai_rest`
- `endpoint`, `endpoint_route_handler` (`OCA/web-api`) & `component`, `component_event` (`OCA/connector`)

### Server-Wide Modules
In `odoo.conf`, include `queue_job` (and `fastapi` if using `ansis_ai_rest`) in `server_wide_modules`:

```ini
server_wide_modules = web,queue_job,fastapi
```

### Python Dependencies
- `requests` and `cryptography` (required by `ansis_ai_base` for Fernet BYOK & token encryption)
- `google-genai >= 3.8.0` (required by `ansis_ai_gemini`)
- `google-adk` and `litellm` (optional, required by `ansis_ai_adk` for ADK multi-agent orchestration)
- `pydantic` (required by `ansis_ai_rest`, alongside `fastapi`, `a2wsgi`, `ujson`)

### Optional: PostgreSQL `pgvector`
For hardware-accelerated HNSW cosine similarity indexing (`1536` dimensions) on **both** long-term semantic memory (`ai.agent.memory` → `ai_agent_memory_embedding` in `ansis_ai_base`) and document RAG (`ai.knowledge.chunk` in `ansis_ai_knowledge`), install the `pgvector` extension on PostgreSQL (`CREATE EXTENSION IF NOT EXISTS vector;`). Both models automatically fall back to pure-Python cosine similarity (and keyword search if unembedded) when `pgvector` is absent.

### System Parameters (`ir.config_parameter`)
- `ansis_ai.encryption_key` — Auto-generated Fernet secret for encrypting personal BYOK keys (`ai.user.api.key`), provider fallback keys, HTTP API tokens, and MCP Bearer tokens.
- `ansis_ai.cli_allowed_binaries` — Comma-separated bare executable allowlist for `cli_command` skills (default: `git,jq,python3,curl,ls,cat,rg`).

---

## 2. Installation

### Recommended Discuss-First + Gemini + Workspace Install
```bash
odoo -c /path/to/odoo.conf -d <db_name> \
  -i ansis_ai_base,ansis_ai_gemini,ansis_ai_discuss,ansis_ai_workspace \
  --stop-after-init
```

### Full 7-Addon Suite Install
```bash
odoo -c /path/to/odoo.conf -d <db_name> \
  -i ansis_ai_base,ansis_ai_gemini,ansis_ai_workspace,ansis_ai_adk,ansis_ai_knowledge,ansis_ai_discuss,ansis_ai_rest \
  --stop-after-init
```

After installation:
1. Follow the **[User Guide & API Key Setup](11_USER_GUIDE_AND_API_KEYS.md)** to obtain a Google AI Studio Gemini key (`https://aistudio.google.com/apikey`) or Ollama Cloud key (`https://ollama.com/settings/keys`).
2. Users can enter personal encrypted API keys and `USER.md` context directly in **AI Agents → My AI Settings** across **Google Gemini**, **Ollama Cloud**, **OpenAI**, and **Anthropic Claude** (or administrators can enable a company fallback key under **AI Agents → Configuration → LLM Providers**).
3. Open **AI Agents** (lands directly on **AI Virtual Agents**) to configure `SOUL.md`, `AGENTS.md`, `REFERENCE.md`, and assigned skills, then click **Chat in Discuss** to open a 1:1 DM.
4. Press **`Alt+Shift+A`** anywhere in Odoo to open the Quick-Ask Drawer (with **Discuss** and **Workspace** buttons), or open **AI Agents → Operations → AI Studio**.
5. Open **AI Agents → Documentation** anytime to jump back to this portal.
