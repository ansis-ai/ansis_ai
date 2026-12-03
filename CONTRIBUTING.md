# Contributing to ANSIS AI Agent Suite

Thank you for contributing to **`ansis_ai`** (`LGPL-3`) for Odoo 18.0 Community Edition.

## Security & Licensing Rules

- All contributions must be licensed under **`LGPL-3`**.
- Skill & tool execution handlers **must preserve human user ACL boundaries** (`self.env(user=human_user)`) and never bypass access checks with unguarded `sudo()` for user-triggered actions.
- High-impact write tools should declare approval gating compatible with `ai.agent.approval`.

## Odoo 18 & Linting Standards

- Use Odoo 18 `<list>` views and direct attribute expressions (`invisible="..."`, `readonly="..."`, `required="..."`).
- Follow `__manifest__.py` data load order: `security/` → `data/` → `views/`.
- Run `pre-commit run --all-files` (`ruff`, `pylint-odoo`, `prettier`).

## Documentation (Option A)

Verify docs locally with `uv tool run zensical build` (do not commit the generated `site/` folder):

```bash
uv tool run zensical build
```
