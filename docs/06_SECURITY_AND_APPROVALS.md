# Security, BYOK Isolation & Approvals

AI safety inside Odoo enforces ERP record rules, isolates personal API credentials, hardens external HTTP/CLI/MCP boundaries, and requires human confirmation on sensitive mutations.

---

## 1. Security Groups (`ai_security_groups.xml`)

| Group XML ID | Category | Scope |
| :--- | :--- | :--- |
| `ansis_ai_base.group_ai_agent_user` | `AI Agent System / User` | Use AI Workspace & agents, manage own BYOK keys & personal memories, view own sessions & usage logs |
| `ansis_ai_base.group_ai_agent_manager` | `AI Agent System / Administrator` | Full administrative access to agents (`SOUL.md`/`AGENTS.md`), roles, skills, LLM providers, pricing, MCP servers, knowledge collections & oversight |
| `ansis_ai_base.group_ai_agent` | `AI Virtual Agent Service Account` | Minimal internal service group for Virtual AI `res.users` accounts |

---

## 2. Human Security Context (`self.env(user=human_user)`)

Agents never borrow administrator privileges when performing ERP queries or actions for a user. Skills execute inside `self.env(user=human_user)` so every Odoo `ir.rule` and model ACL belonging to the human requester stays active.

---

## 3. Encrypted Multi-Provider BYOK Vault (`ai.user.api.key`)

- Personal user API keys (`gemini`, `ollama`, `openai`, `anthropic`, `generic_openai`, `hermes`) are encrypted at rest using Fernet (`ansis_ai.encryption_key` in `ir.config_parameter`).
- Strict owner-only `ir.rule` (`rule_ai_user_api_key_owner_only`) ensures users can only read/write their own key records; masked previews (`AIza••••1234`) are shown in UI, and plaintext keys are never returned to browser JavaScript.
- Optional company fallback keys on `llm.provider` (`encrypted_api_key`, `allow_company_fallback`) are similarly encrypted at rest.

---

## 4. Inline Needs You Approval Gates & Scopes (`ai.agent.approval`, `ai.session.skill.grant`)

Tier-2 ERP write skills (`odoo_post_chatter`, `odoo_schedule_activity`, `odoo_create_record`, `odoo_write_record`), CLI commands, and synced MCP tools default to `approval_required=True`. When invoked, execution pauses and presents an inline **Needs You** card inside the Workspace (plus `bus.bus` notification):

- **Allow once** (`scope='once'`): Executes this single call and resumes the streaming turn.
- **Allow for this chat** (`scope='session'`): Creates an `ai.session.skill.grant` scoped strictly to `(session_id, skill_id, user_id)` so subsequent calls in the same chat run smoothly without affecting other chats.
- **Deny** (`action_reject`): Blocks execution cleanly and returns a denial signal to the model.

---

## 5. External Tool Hardening (`http_api`, `cli_command`, `mcp_tool`)

- **HTTP API (`http_api`) SSRF Protection:** `_validate_http_target()` checks resolved DNS/IP addresses and blocks loopback (`127.0.0.1`), private LAN ranges, link-local / cloud metadata IPs (`169.254.169.254`), multicast, and `.local` hosts unless `http_allow_private_network=True`, with optional domain allowlisting (`http_allowed_domains`) and encrypted Bearer tokens (`encrypted_http_token`).
- **Sandboxed CLI (`cli_command`):** Requires bare binary names validated against `ir.config_parameter` **`ansis_ai.cli_allowed_binaries`** (default: `git,jq,python3,curl,ls,cat,rg`) and invokes `subprocess.run(argv, shell=False)`—preventing shell injection.
- **Remote MCP (`ai.mcp.server`):** Stores Bearer tokens Fernet-encrypted (`encrypted_auth_token`) and defaults synced `mcp_tool` skills to `default_approval_required=True`.
