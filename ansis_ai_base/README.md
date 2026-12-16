# Ansis AI Agent: Core Engine (`ansis_ai_base`)

**Ansis AI Base** provides the core runtime foundation for AI Virtual Users in Odoo 18, featuring the full suite of **Hermes autonomous architecture** capabilities.

## Features
- **Virtual User AI Agents (`res.users`)**: `SOUL.md` personality, `AGENTS.md` operating rules, and role archetypes (`ai.agent.role`).
- **Dynamic Sandboxed Skill Engine (`ai.skill`)**: Supports `python_method`, `server_action`, `composite`, `safe_eval`, SSRF-guarded `http_api`, `shell=False` allowlisted `cli_command`, and remote `mcp_tool` (`ai.mcp.server`), executed in `self.env(user=human_user)` alongside the Starter Tiered ERP Skill Pack.
- **Multi-Provider BYOK & Pricing (`ai.user.api.key`, `llm.provider`, `llm.model.price`, `ai.usage.log`)**: Fernet-encrypted per-user API keys with owner-only `ir.rule`, Ollama Cloud & OpenAI-compatible SSE streaming (`iter_openai_sse_stream`), `per_token`/`subscription`/`free_local` pricing modes, and per-message/session/todo/record cost attribution.
- **`pgvector` Long-Term Semantic Memory (`ai.agent.memory`, `hooks.py`)**: 1536-dim HNSW cosine indexing (`ai_agent_memory_embedding`) with pure-Python cosine + keyword fallbacks, `odoo_manage_memory`, and `USER.md` user profiles.
- **Pluggable Workspace Adapter (`ai.workspace.adapter`) & Session Grants (`ai.session.skill.grant`)**: Decouples UI frontends from backend engines and tracks `Allow for this chat` approval grants.
- **Hermes Session Todo Planning (`ai.agent.todo`)**, **Sub-Agent Delegation (`ai.agent.subtask`)**, **HITL Approvals (`ai.agent.approval`)**, and **Autonomous Scheduled Jobs (`ai.agent.cron`)**.

## Dependencies
- `base`, `mail`, `queue_job` (OCA/queue)
- Python: `requests`, `cryptography`

## Documentation & Support

- **Documentation:** [Core Engine Guide (`docs/02_AI_CORE_ENGINE.md`)](https://ansis-ai.github.io/ansis_ai/02_AI_CORE_ENGINE/) · [Security, BYOK & Approvals (`docs/06_SECURITY_AND_APPROVALS.md`)](https://ansis-ai.github.io/ansis_ai/06_SECURITY_AND_APPROVALS/)
- **Bug Tracker:** Issues are tracked on [GitHub Issues](https://github.com/ansis-ai/ansis_ai/issues).

## Maintainers

- **ANSIS Pte Ltd** — [@lohwswilson](https://github.com/lohwswilson)

## License

Licensed under **LGPL-3** (see [LICENSE](../LICENSE)).
