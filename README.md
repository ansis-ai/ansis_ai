# ANSIS AI Agent Suite (Odoo 18.0 Community)

[![License: LGPL-3](https://img.shields.io/badge/License-LGPL--3-blue.svg)](https://www.gnu.org/licenses/lgpl-3.0)
[![Odoo Version](https://img.shields.io/badge/Odoo-18.0%20Community-875A7B.svg)](https://www.odoo.com/)
[![Documentation](https://img.shields.io/badge/Docs-Zensical%20Portal-4F46E5.svg)](https://ansis-ai.github.io/ansis_ai/)

**Enterprise-grade autonomous AI Virtual Users & Conduit-Style Workspace for Odoo 18.0 Community (`LGPL-3`)** combining virtual `res.users` personas (`SOUL.md` & `AGENTS.md`), multi-provider LLMs (Google Gemini Interactions API, Ollama Cloud, Local Ollama, OpenAI, Anthropic), `pgvector` HNSW semantic memory & RAG, exact per-message/task/record cost tracking, extensible HTTP/CLI/MCP tools, Discuss `@mentions`, and FastAPI/REST streaming.

📖 **Full Documentation Portal:** [https://ansis-ai.github.io/ansis_ai/](https://ansis-ai.github.io/ansis_ai/) · **[Requirements & Spec](docs/08_REQUIREMENTS_AND_SPEC.md)**

---

## Available addons

[//]: # (addons)

| Addon | Version | Status | Maintainers | Summary |
| :--- | :--- | :--- | :--- | :--- |
| [ansis_ai_base](ansis_ai_base/) | `18.0.1.0.0` | Beta | [@lohwswilson](https://github.com/lohwswilson) | Core AI Virtual Users (`res.users`), `SOUL.md` / `AGENTS.md` / `USER.md` / `REFERENCE.md`, `pgvector` HNSW `ai.agent.memory`, Fernet BYOK vault, `llm.model.price`, `ai.usage.log`, cursor-safe `ai_stream_engine.py`, extensible `ai.skill`, `ai.mcp.server`, and `ai.workspace.adapter` |
| [ansis_ai_gemini](ansis_ai_gemini/) | `18.0.1.0.0` | Beta | [@lohwswilson](https://github.com/lohwswilson) | Official `google-genai >= 3.8.0` `v1` Interactions API (`gemini-4-hydrogen`, `gemini-4-neon`, `gemini-4-carbon`, `gemini-3.5-flash-lite`, `gemini-embedding-2` w/ `output_dimensionality=1536`), multimodal `ir.attachment` bridge, and Google Search grounding |
| [ansis_ai_workspace](ansis_ai_workspace/) | `18.0.1.0.0` | Beta | [@lohwswilson](https://github.com/lohwswilson) | Conduit 3-pane OWL 2 **AI Studio**, self-service **My AI Settings** (4-provider BYOK + `USER.md`), global Systray Quick-Ask Drawer (`Alt+Shift+A`) w/ `Viewing` chip, SSE + `bus.bus` streaming, and inline Needs You approvals |
| [ansis_ai_adk](ansis_ai_adk/) | `18.0.1.0.0` | Beta | [@lohwswilson](https://github.com/lohwswilson) | Optional Google ADK (`google-adk`) + `LiteLlm` runtime behind `ai.workspace.adapter`: `SequentialAgent` / `ParallelAgent` / `LoopAgent` pipelines, `OdooSessionService`, `OdooPgVectorMemoryService`, Needs You gates & `ai.usage.log` |
| [ansis_ai_discuss](ansis_ai_discuss/) | `18.0.2.0.0` | Beta | [@lohwswilson](https://github.com/lohwswilson) | Discuss-first UX: 1-click **Chat in Discuss**, live `bus.bus` Markdown streaming for 1:1 DMs & `@mentions`, inline OWL 2 `DiscussApprovalCard` with auto-resume, and `ai.usage.log` tracking |
| [ansis_ai_knowledge](ansis_ai_knowledge/) | `18.0.1.0.0` | Beta | [@lohwswilson](https://github.com/lohwswilson) | Enterprise RAG (`ai.knowledge.collection`, `ai.knowledge.chunk`) backed by PostgreSQL `pgvector` HNSW indexing (1536 dims) + pure-Python cosine fallback, `queue_job` embeddings, and `odoo_knowledge_search` |
| [ansis_ai_rest](ansis_ai_rest/) | `18.0.1.0.0` | Beta | [@lohwswilson](https://github.com/lohwswilson) | OCA `fastapi` router (`/api/v1/ai/agent/chat`, `/chat/stream` SSE, `/tools/execute`, `/session/{id}/history`, `/knowledge/search`), Swagger `/api/v1/docs`, OCA `base_rest` services & JSON endpoints |

[//]: # (end addons)

---

## OCA & Deployment Structure

This repository follows **Odoo Community Association (OCA) 18.0** multi-addon conventions:

- **[oca_dependencies.txt](oca_dependencies.txt)** & **[requirements.txt](requirements.txt)** — Upstream OCA repositories (`OCA/queue`, `OCA/rest-framework`, `OCA/web-api`, `OCA/connector`) and Python package dependencies.
- **Per-addon OCA packaging (`<addon>/`):** Standardized `__manifest__.py` metadata (`author`, `website`, `license`, `development_status`, `maintainers`), `pyproject.toml` (`whool`), `README.md`, and `readme/` fragments (`DESCRIPTION.md`, `USAGE.md`, `CONTRIBUTORS.md`).
- **Quality & Documentation:** [`.pre-commit-config.yaml`](.pre-commit-config.yaml), [`.editorconfig`](.editorconfig), CI & Pages workflows under `.github/workflows/`, [`ROADMAP.md`](ROADMAP.md), [`IMPLEMENTATION.md`](IMPLEMENTATION.md), [`CHANGELOG.md`](CHANGELOG.md), [`CONTRIBUTING.md`](CONTRIBUTING.md), and Zensical chapters [`docs/`](docs/index.md).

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

## Bug Tracker

Bugs are tracked on [GitHub Issues](https://github.com/ansis-ai/ansis_ai/issues). Before opening a report, check if the issue has already been logged and include the addon name (`ansis_ai_*`), Odoo version (`18.0`), and sanitized logs.

## Maintainers

- **ANSIS Pte Ltd** — [@lohwswilson](https://github.com/lohwswilson)

## License

Licensed under [**LGPL-3**](LICENSE).
