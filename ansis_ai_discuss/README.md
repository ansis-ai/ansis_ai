# Ansis AI Discuss Bridge (`ansis_ai_discuss`)

**Ansis AI Discuss Bridge** (`18.0.2.0.0`, `LGPL-3`) integrates AI Virtual Agents directly into native **Odoo Discuss** 1:1 Direct Messages and channel `@mentions` using the shared cursor-safe streaming engine (`ai_stream_engine.py`).

## Features

- **1-Click "Chat in Discuss" (`res.users.action_open_discuss_chat`):** Launches or reuses a pinned 1:1 Discuss DM channel and active `ai.agent.session` from **AI Agents → AI Virtual Agents** list rows and user form stat buttons.
- **Live `bus.bus` Markdown Streaming (`ai_discuss_runner.py`):** Intercepts 1:1 DM prompts and channel `@AgentName` mentions, streams responses over short-lived PostgreSQL cursors (`Registry(dbname).cursor()`), renders Markdown to sanitized HTML, and pushes throttled chunk updates over `_bus_send_store` without `(edited)` markers.
- **Inline OWL 2 "Needs You" Cards (`DiscussApprovalCard`):** Renders interactive approval (**Approve Once**, **Allow for Session**, **Deny**) and clarification (option chips + **Send Answer**) controls directly inside Discuss `mail.Message` bubbles via `/ansis_ai/discuss/approval/resolve`, updating status live and auto-resuming the AI turn.
- **Usage & Cost Logging:** Records token and USD usage per Discuss turn into `ai.usage.log` (visible under **AI Agents → Operations → Usage & Cost Logs**).

## Dependencies

- `ansis_ai_base`, `mail`

## Documentation & Support

- **Documentation:** [Discuss & Chatter Guide (`docs/04_DISCUSS_AND_CHATTER.md`)](https://ansis-ai.github.io/ansis_ai/04_DISCUSS_AND_CHATTER/) · [User Guide & API Keys (`docs/11_USER_GUIDE_AND_API_KEYS.md`)](https://ansis-ai.github.io/ansis_ai/11_USER_GUIDE_AND_API_KEYS/)
- **Bug Tracker:** Issues are tracked on [GitHub Issues](https://github.com/ansis-ai/ansis_ai/issues).

## Maintainers

- **ANSIS Pte Ltd** — [@lohwswilson](https://github.com/lohwswilson)

## License

Licensed under **LGPL-3** (see [LICENSE](../LICENSE)).
