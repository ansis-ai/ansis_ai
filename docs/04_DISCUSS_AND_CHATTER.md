# Discuss & Chatter Integration

Provided by **`ansis_ai_discuss`**, this addon makes native **Odoo Discuss** the primary conversational surface for AI Virtual Agents (`res.users` with `is_ai_agent = True`), powered by the shared cursor-safe streaming engine (`ansis_ai_base/models/ai_stream_engine.py`).

---

## 1. Configuration-First App & "Chat in Discuss"

- Opening the **AI Agents** app lands managers directly on **AI Virtual Agents** (`res.users` configuration list & form) to edit `SOUL.md`, `AGENTS.md`, `REFERENCE.md`, Assigned Skills, and LLM Provider bindings.
- Both managers and users can open **AI Agents → My AI Settings** (`ansis_ai_workspace.settings`) for self-service 4-provider BYOK keys and personal `USER.md` context.
- Every AI Virtual Agent row and form includes a **Chat in Discuss** button (`res.users.action_open_discuss_chat()`), which creates or reuses a pinned 1:1 `discuss.channel` DM and active `ai.agent.session`, and opens **Odoo Discuss** directly (`context: {'active_id': 'discuss.channel_<id>'}`).
- The Global Systray **Quick-Ask Drawer** (`Alt+Shift+A`) also includes a **Discuss** button (`openAgentInDiscuss`) alongside **AI Studio Workspace** (`AI Agents → Operations → AI Studio`).

---

## 2. Live Streaming 1:1 DMs & `@Mentions`

- Sending a message (or image/PDF attachment) in a 1:1 DM with an AI Virtual Agent or **`@Mentioning`** an agent in a channel immediately posts a lightweight `Thinking…` placeholder message and launches `run_discuss_turn_async` via `cr.postcommit`.
- Using short-lived `Registry(dbname).cursor()` steps, the runner consumes `stream_turn_events` (supporting Google Gemini, Ollama Cloud / Local Ollama, OpenAI, Claude, and `ansis_ai_adk` pipelines), safely converts Markdown to sanitized HTML (`render_discuss_markdown`), and pushes throttled chunk updates directly over Odoo `bus.bus` (`_bus_send_store`) without adding `(edited)` markers.

---

## 3. Inline "Needs You" Approval & Clarification Cards

- When a tool call hits a gated skill (`approval_required=True`) or clarification request (`ai.agent.approval`), `ansis_ai_discuss` binds `mail.message.ai_approval_id` and injects serialized `ai_approval` metadata via `MailMessage._to_store(store)`.
- The OWL 2 `DiscussApprovalCard` component (`message_patch.xml`, `message_model_patch.js`) renders inline **Needs You** controls right inside the Discuss message bubble:
  - **Tool approvals:** `Approve Once` · `Allow for Session` · `Deny`
  - **Clarifications:** clickable option pills + free-text **Send Answer**
- Resolving via `/ansis_ai/discuss/approval/resolve` updates the inline card status live over `bus.bus` and automatically resumes the AI turn (`resume_only=True`) in the same Discuss thread.
