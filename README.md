# ANSIS AI Agent Suite (Odoo 18.0 Community)

[![License: LGPL-3](https://img.shields.io/badge/License-LGPL--3-blue.svg)](https://www.gnu.org/licenses/lgpl-3.0)
[![Odoo Version](https://img.shields.io/badge/Odoo-18.0%20Community-875A7B.svg)](https://www.odoo.com/)
[![Documentation](https://img.shields.io/badge/Docs-Zensical%20Portal-4F46E5.svg)](https://ansis-ai.github.io/ansis_ai/)

**Enterprise-grade autonomous AI Virtual Users & Conduit-Style Workspace for Odoo 18.0 Community (`LGPL-3`)** combining virtual `res.users` personas (`SOUL.md` & `AGENTS.md`), multi-provider LLMs (Google Gemini Interactions API, Ollama Cloud, Local Ollama, OpenAI, Anthropic), `pgvector` HNSW semantic memory & RAG, exact per-message/task/record cost tracking, extensible HTTP/CLI/MCP tools, Discuss `@mentions`, and FastAPI/REST streaming.

📖 **Full Documentation Portal:** [https://ansis-ai.github.io/ansis_ai/](https://ansis-ai.github.io/ansis_ai/) · **[Requirements & Spec](docs/08_REQUIREMENTS_AND_SPEC.md)**

---

## Architecture: 7 Modular Addons

| Module | Dependencies | Key Capabilities |
| :--- | :--- | :--- |
| **`ansis_ai_base`** | `base`, `mail`, `queue_job` | Virtual AI `res.users`, `SOUL.md` / `AGENTS.md` / `USER.md` / `REFERENCE.md`, `pgvector` HNSW `ai.agent.memory`, multi-provider Fernet BYOK vault (`ai.user.api.key`), `llm.model.price`, `ai.usage.log`, Ollama Cloud & OpenAI-compatible SSE streaming, extensible `ai.skill` (`python_method`, `server_action`, `composite`, `safe_eval`, `http_api`, `cli_command`, `mcp_tool`), `ai.mcp.server`, `ai.session.skill.grant`, and `ai.workspace.adapter` |
| **`ansis_ai_gemini`** | `ansis_ai_base` | Official `google-genai >= 3.8.0` `v1` Interactions API engine (`gemini-4-hydrogen`, `gemini-4-neon`, `gemini-4-carbon`, `gemini-3.5-flash-lite`, `gemini-embedding-2` w/ `output_dimensionality=1536`), multimodal `ir.attachment` bridge, Google Search grounding citations |
| **`ansis_ai_workspace`** | `ansis_ai_base`, `web`, `bus`, `mail` | Conduit-style 3-pane OWL 2 Workspace (`ansis_ai_workspace.app`), global Systray Quick-Ask Drawer (`Alt+Shift+A`) with active-record `Viewing` chip, cursor-safe hybrid SSE + `bus.bus`, inline Needs You approvals (`Allow once` / `Allow for this chat` / `Deny`), per-message cost pills, 4-provider BYOK tabs, self-service `USER.md` editor & Persona/Tools inspector |
| **`ansis_ai_adk`** | `ansis_ai_base`, `ansis_ai_workspace` | Optional pluggable Google ADK (`google-adk`) + `LiteLlm` runtime behind `ai.workspace.adapter`: `SequentialAgent` / `ParallelAgent` / `LoopAgent` multi-agent pipelines, `OdooSessionService`, `OdooPgVectorMemoryService`, Needs You callback gate & `ai.usage.log` attribution |
| **`ansis_ai_knowledge`** | `ansis_ai_base` | Enterprise RAG (`ai.knowledge.chunk`) backed by PostgreSQL `pgvector` HNSW indexing (1536 dimensions) + pure-Python cosine fallback, async embedding via `queue_job`, and `odoo_knowledge_search` skill tool |
| **`ansis_ai_discuss`** | `ansis_ai_base`, `mail` | Odoo Discuss 1:1 DMs, `@AgentName` mentions in channels and record chatters, real-time approval notifications, asynchronous background reasoning |
| **`ansis_ai_rest`** | `ansis_ai_base`, `base_rest`, `fastapi` | OCA `fastapi` router (`/api/v1/ai/agent/chat`, `/chat/stream` SSE token streaming, `/tools/execute`, `/session/{id}/history`, `/knowledge/search`), Swagger `/api/v1/docs`, `base_rest` services & JSON endpoints |

---

## Requirements

- **Odoo:** `18.0` Community Edition
- **OCA Modules:** `queue_job` (`OCA/queue`), `fastapi` & `base_rest` (`OCA/rest-framework` when using `ansis_ai_rest`)
- **PostgreSQL (optional):** `pgvector` extension for HNSW vector search (`ai.agent.memory` and `ai.knowledge.chunk` both fall back automatically to pure-Python cosine similarity if `pgvector` is not installed)
- **Python Packages:** `requests`, `cryptography`, `google-genai >= 3.8.0` (for `ansis_ai_gemini`), `google-adk` & `litellm` (for `ansis_ai_adk`), `pydantic` (plus `fastapi` stack for `ansis_ai_rest`)

---

## Quick Installation

```bash
odoo -c /path/to/odoo.conf -d <db_name> \
  -i ansis_ai_base,ansis_ai_gemini,ansis_ai_workspace,ansis_ai_adk,ansis_ai_knowledge,ansis_ai_discuss,ansis_ai_rest \
  --stop-after-init
```

Access **AI Agents → Documentation** inside Odoo anytime to open the hosted manual.

---

## License & Author

- **License:** [LGPL-3](LICENSE)
- **Author:** ANSIS Pte Ltd / ANSIS Community
