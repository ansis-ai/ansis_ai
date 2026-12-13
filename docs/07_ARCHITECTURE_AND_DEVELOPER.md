# Architecture & Developer Guide

Reference for developers extending skills, providers, adapters, RAG pipelines, or workspace UI in **`ansis_ai`**.

---

## 1. Repository Layout (7-Addon Suite)

```text
ansis_ai/
├── zensical.toml                # Zensical documentation config (Option A)
├── .github/workflows/docs.yml   # GitHub Pages auto-deploy
├── ROADMAP.md / CHANGELOG.md    # Horizon tracking & release history
├── docs/                        # Markdown manual (01–10)
├── ansis_ai_base/               # Core engine: agents, SOUL/AGENTS/USER/REFERENCE, pgvector memory, BYOK, pricing, skills, MCP, adapter
├── ansis_ai_gemini/             # Google Gemini SDK (google-genai) Interactions API provider + multimodal file bridge
├── ansis_ai_workspace/          # Conduit OWL 2 3-pane workspace, Systray Quick-Ask (Alt+Shift+A), SSE controller
├── ansis_ai_adk/                # Optional Google ADK + LiteLlm multi-agent runtime behind ai.workspace.adapter
├── ansis_ai_knowledge/          # pgvector RAG knowledge collections & chunks + migration hooks
├── ansis_ai_discuss/            # Discuss channel & chatter listeners
└── ansis_ai_rest/               # FastAPI routers, schemas, base_rest services & controllers
```

When deploying via `cstation github repo clone` (`18.0.oca.yml`), include all required modules in `includes:` targeting your deployment addons folder (e.g., `OCA/`).

---

## 2. Key Architectural Contracts

### Pluggable `ai.workspace.adapter`
Frontend components and `ansis_ai_workspace` endpoints talk to an abstract `ai.workspace.adapter` model (`adapter_code = 'native'`). Future adapters (e.g., Phase 4 external `hermes serve`) override adapter methods while preserving UI contracts.

### Cursor-Safe SSE Streaming
`/ansis_ai/workspace/stream` wraps ORM work inside short-lived `with_env(fn)` transactions using `Registry(db).cursor()`, committing and closing PostgreSQL connections before streaming Gemini `interactions.create(stream=True)` or OpenAI/Ollama Cloud `iter_openai_sse_stream(req_cfg)` responses. Reverse proxies (Nginx/Traefik) honor `X-Accel-Buffering: no`.

### Extending Agent Skills
Register new capabilities via `ai.skill` records (XML data or **AI Agents → Configuration → Agent Skills**):
1. Choose `skill_type`: `python_method`, `server_action`, `composite`, `safe_eval`, `http_api`, `cli_command`, or `mcp_tool`.
2. Define JSON input schemas (`input_schema`).
3. Execute ERP logic under `self.env(user=human_user)` rather than `sudo()`, and mark mutations with `approval_required=True`.

---

## 3. Running Automated Tests (Stage 1 Local Verification)

Run all unit, integration, and HTTP/SSE tests against local PostgreSQL (`pgvector/pgvector:pg18`):

```bash
python3 odoo-bin -c odoo.conf \
  --addons-path="/opt/PW/PW.18.0/addons,/opt/PW/PW_ADDONS.18.0/ansis_ai,/opt/PW/PW_ADDONS.18.0/OCA,/opt/PW/OpenUpgrade_18.0" \
  --http-port=8099 --gevent-port=8199 \
  -d ansis_ai_test -u ansis_ai_base,ansis_ai_gemini,ansis_ai_workspace,ansis_ai_adk \
  --test-tags /ansis_ai_base,/ansis_ai_gemini,/ansis_ai_workspace,/ansis_ai_adk \
  --stop-after-init
```

---

## 4. Building Docs Locally

```bash
zensical build
```

> Do not commit the generated `site/` folder. Pushes to `18.0` automatically publish via `.github/workflows/docs.yml`.
