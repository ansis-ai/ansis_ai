# Changelog

All notable changes to the **ANSIS AI Agent Suite** are documented in this file.

## [18.0.1.0.0] - 2026-12-03

### Added
- **Initial multi-addon repository release** (`ansis-ai/ansis_ai`, `LGPL-3`, Odoo 18.0):
  - **`ansis_ai_base`**: Virtual AI `res.users`, `ai.agent.role` / `SOUL.md` personas, `ai.skill` & `ai.skill.action` execution sandboxed to invoking human user context, `ai.agent.todo` planning, `ai.agent.subtask` delegation, `ai.agent.approval` HITL gates, `ai.agent.memory` & `ai.user.profile`, `ai.agent.cron`, and multi-provider `llm.provider` connector.
  - **`ansis_ai_knowledge`**: `ai.knowledge.chunk` collection & semantic search (`odoo_knowledge_search`) with PostgreSQL `pgvector` HNSW indexing (1536 dims) and pure-Python cosine fallback.
  - **`ansis_ai_discuss`**: Odoo Discuss 1:1 DMs, `@Agent` mentions in channels & chatter, and inline approval cards.
  - **`ansis_ai_rest`**: OCA `fastapi` SSE streaming router (`/api/v1/ai/agent/chat/stream`), OpenAPI/Swagger (`/api/v1/docs`), OCA `base_rest` services, and JSON endpoints.
- **Option A Zensical Documentation Portal** (`docs/`, `zensical.toml`, `.github/workflows/docs.yml`, and **AI Agents → Documentation** menu link).
