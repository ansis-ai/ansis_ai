# ANSIS AI Agent Suite (Odoo 18.0 Community)

[![License: LGPL-3](https://img.shields.io/badge/License-LGPL--3-blue.svg)](https://www.gnu.org/licenses/lgpl-3.0)
[![Odoo Version](https://img.shields.io/badge/Odoo-18.0%20Community-875A7B.svg)](https://www.odoo.com/)
[![Documentation](https://img.shields.io/badge/Docs-Zensical%20Portal-4F46E5.svg)](https://ansis-ai.github.io/ansis_ai/)

**Enterprise-grade autonomous AI Virtual Users for Odoo 18.0 Community (`LGPL-3`)** implementing Hermes Agentic Architecture—combining first-class virtual `res.users` personas, dynamic skill execution, `pgvector` HNSW knowledge RAG, Discuss `@mentions`, and a streaming FastAPI/REST gateway.

📖 **Full Documentation Portal:** [https://ansis-ai.github.io/ansis_ai/](https://ansis-ai.github.io/ansis_ai/)

---

## Architecture: 4 Modular Addons

| Module | Dependencies | Key Capabilities |
| :--- | :--- | :--- |
| **`ansis_ai_base`** | `base`, `mail`, `queue_job` | Virtual AI `res.users` identities, `SOUL.md` & `USER.md` profiles, skill sandboxing (`ai.skill`) running under human `self.env(user=...)`, session todo planning (`ai.agent.todo`), child sub-agent delegation (`ai.agent.subtask`), human-in-the-loop approvals (`ai.agent.approval`), persistent memory (`ai.agent.memory`), scheduled agent crons (`ai.agent.cron`), multi-provider LLM router (`llm.provider`) |
| **`ansis_ai_knowledge`** | `ansis_ai_base` | Enterprise RAG (`ai.knowledge.chunk`) backed by PostgreSQL `pgvector` HNSW indexing (1536 dimensions) + pure-Python cosine fallback, async embedding via `queue_job`, and `odoo_knowledge_search` skill tool |
| **`ansis_ai_discuss`** | `ansis_ai_base`, `mail` | Odoo Discuss 1:1 DMs, `@AgentName` mentions in channels and record chatters, real-time approval notifications, asynchronous background reasoning |
| **`ansis_ai_rest`** | `ansis_ai_base`, `base_rest`, `fastapi` | OCA `fastapi` router (`/api/v1/ai/agent/chat`, `/chat/stream` SSE token streaming, `/tools/execute`, `/session/{id}/history`, `/knowledge/search`), Swagger `/api/v1/docs`, `base_rest` services & JSON endpoints |

---

## Requirements

- **Odoo:** `18.0` Community Edition
- **OCA Modules:** `queue_job` (`OCA/queue`), `fastapi` & `base_rest` (`OCA/rest-framework` when using `ansis_ai_rest`)
- **PostgreSQL (optional):** `pgvector` extension for HNSW vector search (`ansis_ai_knowledge` includes automatic pure-Python cosine similarity fallback if `pgvector` is not installed)
- **Python Packages:** `requests`, `pydantic` (plus `fastapi` stack for `ansis_ai_rest`)

---

## Quick Installation

```bash
odoo -c /path/to/odoo.conf -d <db_name> \
  -i ansis_ai_base,ansis_ai_knowledge,ansis_ai_discuss,ansis_ai_rest \
  --stop-after-init
```

Access **AI Agents → Documentation** inside Odoo anytime to open the hosted manual.

---

## License & Author

- **License:** [LGPL-3](LICENSE)
- **Author:** ANSIS Pte Ltd / ANSIS Community
