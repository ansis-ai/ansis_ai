# Ansis AI: Conduit Agent Workspace (`ansis_ai_workspace`)

**Ansis AI Workspace** delivers a Conduit-inspired multi-bot OWL 2 AI workspace and global Quick-Ask Drawer inside Odoo 18.0 Community (`LGPL-3`).

## Features
- **3-Pane OWL 2 Workspace (`ansis_ai_workspace.app`):** Navigation rail, searchable/pinnable/archivable Bots & Chats sidebar, Markdown transcript with collapsible Thinking & Tool cards, Google Search citations, per-message cost/token/latency pills, slash commands, Stop/Interrupt, and collapsible Right Context Panel.
- **Global Systray Quick-Ask Drawer (`Alt+Shift+A`):** Opens over any Odoo view and automatically attaches the active record as a `Viewing` chip (`res_model`, `res_id`, snapshot fields).
- **Multi-Provider Streaming & Inline Approvals:** Streams Gemini and OpenAI/Ollama Cloud SSE (`/ansis_ai/workspace/stream`) outside PostgreSQL DB cursors, and renders inline Needs You cards (`Allow once` / `Allow for this chat` / `Deny`) backed by `ai.session.skill.grant` and `bus.bus`.
- **Self-Service BYOK & Persona Inspector:** Supports personal API keys across **Google Gemini**, **Ollama Cloud**, **OpenAI**, and **Anthropic Claude** plus live `SOUL.md` / `AGENTS.md` and enabled-tools inspection.

## Dependencies
- `ansis_ai_base`, `web`, `bus`, `mail`

## Documentation & Support

- **Documentation:** [Conduit Workspace & Providers (`docs/09_CONDUIT_WORKSPACE_AND_PROVIDERS.md`)](https://ansis-ai.github.io/ansis_ai/09_CONDUIT_WORKSPACE_AND_PROVIDERS/) · [User Guide & API Keys (`docs/11_USER_GUIDE_AND_API_KEYS.md`)](https://ansis-ai.github.io/ansis_ai/11_USER_GUIDE_AND_API_KEYS/)
- **Bug Tracker:** Issues are tracked on [GitHub Issues](https://github.com/ansis-ai/ansis_ai/issues).

## Maintainers

- **ANSIS Pte Ltd** — [@lohwswilson](https://github.com/lohwswilson)

## License

Licensed under **LGPL-3** (see [LICENSE](../LICENSE)).
