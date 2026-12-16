This module integrates AI Virtual Agents directly into native **Odoo Discuss** 1:1 Direct Messages and channel `@mentions` using the shared cursor-safe streaming engine (`ai_stream_engine.py`).

Key capabilities:

- **1-Click "Chat in Discuss":** Adds a **Chat in Discuss** button on AI Virtual Agent list rows and user forms (`res.users.action_open_discuss_chat`), opening or reusing a pinned 1:1 Discuss DM channel and active `ai.agent.session`.
- **Live `bus.bus` Markdown Streaming:** Intercepts 1:1 DM prompts and channel `@AgentName` mentions, posts a *Thinking…* placeholder, runs `stream_turn_events` over short-lived `Registry(dbname).cursor()` steps, converts Markdown to sanitized HTML (`render_discuss_markdown`), and pushes throttled chunk updates over `_bus_send_store` without `(edited)` markers.
- **Inline OWL 2 "Needs You" Cards (`DiscussApprovalCard`):** Embeds interactive approval and clarification cards right inside `mail.Message` bubbles (**Approve Once**, **Allow for Session**, **Deny**, or option chips + **Send Answer**), updating status live via `/ansis_ai/discuss/approval/resolve` and auto-resuming the AI turn in-thread.
- **Usage & Cost Attribution:** Records token and USD usage per Discuss turn into `ai.usage.log`.
