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
- `requests` (required by `ansis_ai_base`)
- `pydantic` (required by `ansis_ai_rest`, alongside `fastapi`, `a2wsgi`, `ujson`)

### Optional: PostgreSQL `pgvector`
For hardware-accelerated HNSW cosine similarity indexing (`1536` dimensions), install the `pgvector` extension on PostgreSQL (`CREATE EXTENSION IF NOT EXISTS vector;`). If `pgvector` is not installed, `ansis_ai_knowledge` automatically falls back to pure-Python cosine similarity.

---

## 2. Installation

```bash
odoo -c /path/to/odoo.conf -d <db_name> \
  -i ansis_ai_base,ansis_ai_knowledge,ansis_ai_discuss,ansis_ai_rest \
  --stop-after-init
```

After installation:
1. Open **AI Agents → Configuration** (requires `AI Agent System / Administrator`).
2. Configure at least one **LLM Provider** (`llm.provider`: OpenAI, Anthropic, Ollama, or OpenAI-compatible).
3. Assign or create **Agent Roles** (`ai.agent.role`) and virtual **AI Users** (`res.users`).
4. Open **AI Agents → Documentation** anytime to jump back to this portal.
