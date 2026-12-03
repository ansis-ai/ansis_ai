# Architecture & Developer Guide

Reference for developers extending skills, RAG pipelines, or FastAPI routers in **`ansis_ai`**.

---

## 1. Repository Layout (Option 1 Multi-Addon Suite)

```text
ansis_ai/
├── zensical.toml                # Zensical documentation config (Option A)
├── .github/workflows/docs.yml   # GitHub Pages auto-deploy
├── docs/                        # Markdown manual (01–07)
├── ansis_ai_base/               # Core engine, models, LLM providers, security & menus
├── ansis_ai_knowledge/          # pgvector RAG + migration hooks
├── ansis_ai_discuss/            # Discuss channel & chatter listeners
└── ansis_ai_rest/               # FastAPI routers, schemas, base_rest services & controllers
```

When deploying via `cstation github repo clone` (`18.0.oca.yml`), include all 4 modules in `includes:` targeting your deployment addons folder (e.g. `OCA/`).

---

## 2. Extending Agent Skills

Register new capabilities by creating `ai.skill` and `ai.skill.action` records (XML data or via **AI Agents → Configuration → Skills**):

1. Define JSON input parameter schemas matching the target Python method signature.
2. Execute ERP mutations with `self.env(user=human_user)` rather than `sudo()`.
3. Mark high-risk write skills as requiring `ai.agent.approval` confirmation.

---

## 3. Building Docs Locally

```bash
uv tool run zensical build
```

> Do not commit the generated `site/` folder. Pushes to `18.0` automatically publish via `.github/workflows/docs.yml`.
