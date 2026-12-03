# Core Engine (Hermes Virtual Users & Planning)

Provided by **`ansis_ai_base`**, the core engine gives autonomous agents native Odoo user identities, personas, structured planning, and multi-provider LLM routing.

---

## 1. Virtual AI Users & Personas (`res.users`, `ai.agent.role`)

- **Virtual Users:** Agents live as dedicated `res.users` records assigned to `ansis_ai_base.group_ai_agent`.
- **Roles & `SOUL.md`:** Define reusable `ai.agent.role` templates with system instructions, behavioral guidelines (`SOUL.md`), and permitted skills (`ai.skill`).
- **User Profiles (`ai.user.profile`):** Stores `USER.md` context about collaborating human users so agents tailor tone, defaults, and reporting preferences.

---

## 2. Dynamic Skills (`ai.skill`, `ai.skill.action`)

- Register ERP capabilities as typed skills with JSON schemas and modular action chains (`ai.skill.action`).
- When invoked during an `ai.agent.run`, skills execute inside **`self.env(user=human_user)`**—so an agent can never read or mutate Odoo records outside the requesting human user's permissions.

---

## 3. Sessions, Planning & Sub-Agents

- **Sessions & Messages (`ai.agent.session`, `ai.agent.message`):** Persist multi-turn conversations, tool outputs, and structured run logs (`ai.agent.run`).
- **Todo Planning (`ai.agent.todo`):** Breaks complex multi-step objectives into explicit checklist items updated as reasoning progresses.
- **Sub-Agent Delegation (`ai.agent.subtask`):** Spawns isolated child agent subtasks and aggregates synthesized outputs back to the parent session.

---

## 4. Long-Term Memory & Autonomous Crons

- **Agent Memory (`ai.agent.memory`):** Persistent cross-session curated notes (`MEMORY.md` pattern).
- **Scheduled Jobs (`ai.agent.cron`):** Recurring autonomous agent runs (daily briefings, audit checks, queue monitors) triggered on standard Odoo cron intervals.
- **Multi-Provider LLM Connector (`llm.provider`):** Abstracts OpenAI, Anthropic, Ollama, and custom OpenAI-compatible endpoints under centralized provider settings (`res.config.settings`).
