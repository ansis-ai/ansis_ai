# Ansis AI Agent: Core Engine (`ansis_ai_base`)

**Ansis AI Base** provides the core runtime foundation for AI Virtual Users in Odoo 18, featuring the full suite of **Hermes autonomous architecture** capabilities.

## Features
- **Virtual User AI Agents (`res.users`)**: `SOUL.md` identity, personality, and role archetypes (`ai.agent.role`).
- **Dynamic Sandboxed Skill Engine (`ai.skill`)**: Python methods & composite pipelines with JSON schema validation, executed in `self.env(user=human_user)`.
- **Hermes Session Todo Planning (`odoo_manage_todo`)**: In-session task decomposition with `pending`, `in_progress`, `completed`, and `cancelled` states.
- **Sub-Agent Task Delegation (`odoo_delegate_task`)**: Isolated child subagent execution with synthesized parent results.
- **Human-in-the-Loop Action Approvals (`ai.agent.approval`)**: Interactive approvals for sensitive actions.
- **Durable Active Memory Curation (`odoo_manage_memory`)**: `MEMORY.md` (operational notes) & `USER.md` (user preferences).
- **Autonomous Scheduled Jobs (`ai.agent.cron`)**: Recurring cron workflows that run on intervals.
- **LLM Provider Abstraction (`llm.provider`)**: Built-in support for Hermes 3, OpenAI, Anthropic, Ollama, and OpenAI-compatible endpoints.

## Dependencies
- `base`, `mail`, `queue_job` (OCA/queue)
- Python: `requests`
