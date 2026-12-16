<!-- Describe your changes and verify the Odoo 18.0 OCA checklist below -->

## Summary

- **Target Addon(s):** `ansis_ai_...`
- **Change Type:** `[FIX]` / `[IMP]` / `[ADD]` / `[DOC]`

## Checklist

- [ ] Code is licensed under **LGPL-3** (no AGPL-3.0 dependencies introduced).
- [ ] User-triggered ERP tools execute under `self.env(user=human_user)` and preserve Odoo ACLs/`ir.rule`s.
- [ ] Mutating/sensitive tools declare `approval_required=True` compatibility with `ai.agent.approval`.
- [ ] Odoo 18 XML views use `<list>` and direct attributes (`invisible=`, `readonly=`, `required=`).
- [ ] `__manifest__.py` includes `author`, `website`, `license`, `development_status`, and `maintainers`.
- [ ] Addon `readme/` (`DESCRIPTION.md`, `USAGE.md`, `CONTRIBUTORS.md`) and `README.md` are updated if behavior changed.
- [ ] Automated tests and `uv tool run zensical build` pass locally.
- [ ] Zero symlinks added inside addon directories (`find . -type l` is empty).
