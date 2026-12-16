This module delivers a Conduit-inspired OWL 2 workspace, self-service BYOK settings app, and global Quick-Ask Drawer inside Odoo 18.0 Community (`LGPL-3`).

Key capabilities:

- **Global Systray Quick-Ask Drawer (`Alt+Shift+A`):** Ask questions from any Odoo form/list view with an auto-attached `Viewing: <Record>` chip and 1-click **Discuss** and **Workspace** handoffs.
- **My AI Settings (`ansis_ai_workspace.settings`):** Self-service 4-provider BYOK key management (**Google Gemini**, **Ollama Cloud**, **OpenAI**, **Anthropic Claude**) with live **Test Connection** plus personal `USER.md` profile editor.
- **AI Studio 3-Pane Workspace (`ansis_ai_workspace.app`):** Accessible under **AI Agents → Operations → AI Studio**, featuring Bots & Chats sidebar (pin/search/archive), Markdown transcript with collapsible Thinking & Tool cards, Google Search citations, per-message cost/token/latency pills, slash commands, Stop/Interrupt, inline **Needs You** approvals, and persona/tools inspector.
- **Cursor-Safe Streaming:** Delegates to `ansis_ai_base`'s shared `ai_stream_engine.py` over `/ansis_ai/workspace/stream` + `bus.bus` so no PostgreSQL cursors are held open during external LLM calls.
