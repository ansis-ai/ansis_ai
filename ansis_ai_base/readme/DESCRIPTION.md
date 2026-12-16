This module provides the core autonomous AI Virtual User engine for Odoo 18.0 Community Edition (`LGPL-3`).

Key capabilities:

- **AI Virtual Users (`res.users`):** Virtual user records with `SOUL.md` personality, `AGENTS.md` operating rules, on-demand `REFERENCE.md`, and reusable role templates (`ai.agent.role`).
- **Human Security Boundary (`self.env(user=human_user)`):** All user-triggered skills and tools execute strictly inside the invoking human user's Odoo access rights and `ir.rule` boundaries.
- **Extensible Skill Engine (`ai.skill`):** Supports `python_method`, `server_action`, `composite`, `safe_eval`, SSRF-guarded `http_api`, `shell=False` allowlisted `cli_command`, and remote `mcp_tool` (`ai.mcp.server`), plus the Starter Tiered ERP Skill Pack (`odoo_record_summary`, `odoo_read_chatter`, `odoo_aggregate_kpi`, `odoo_post_chatter`, `odoo_schedule_activity`).
- **Multi-Provider BYOK Vault, Pricing & Telemetry:** Fernet-encrypted `ai.user.api.key` (owner-only `ir.rule` across `gemini`, `ollama`, `openai`, `anthropic`, `generic_openai`, `hermes`), `llm.model.price`, `ai.usage.log` attribution, and cursor-safe SSE streaming (`ai_stream_engine.py`, `iter_openai_sse_stream`).
- **Long-Term `pgvector` Semantic Memory:** 1536-dimensional HNSW cosine similarity (`ai_agent_memory_embedding`) with pure-Python cosine and keyword fallbacks, plus `ai.user.profile` (`USER.md`).
- **Planning, Delegation, Approvals & Crons:** Session todos (`ai.agent.todo`), subagent delegation (`ai.agent.subtask`), HITL approvals (`ai.agent.approval`) & session grants (`ai.session.skill.grant`), scheduled jobs (`ai.agent.cron`), and the pluggable `ai.workspace.adapter` contract.
