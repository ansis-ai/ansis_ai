# User Guide & API Key Setup

Start chatting with AI Virtual Agents in native **Odoo Discuss** and **Quick-Ask (`Alt+Shift+A`)** in under five minutes.

---

## 1. Quick-Start Overview (4 Steps)

1. **Get an API key** (Google Gemini recommended for first-time setup, or Ollama Cloud / OpenAI / Claude; local Ollama requires no key).
2. **Save & test your key** in **AI Agents → My AI Settings** (plus your optional personal `USER.md` profile).
3. *(Managers)* **Configure your bots** in **AI Agents → AI Virtual Agents** (`SOUL.md`, `AGENTS.md`, `REFERENCE.md`, LLM Provider, and Skills).
4. **Click `Chat in Discuss`** on any agent row, or press **`Alt+Shift+A`** anywhere in Odoo to ask questions with live record context.

---

## 2. How to Get an API Key

!!! warning "Consumer Google AI Pro / Ultra vs. Gemini Developer API"
    Consumer subscriptions (**Google AI Pro / Ultra** in Gemini web & mobile apps) **do not** include server-to-server Gemini Developer API quota inside Odoo. Use a **Google AI Studio API key**, an **Ollama Cloud / OpenAI / Claude key**, or a key-free **Local Ollama** instance.

### Option A: Google Gemini (`AIza...`) — Recommended

1. Open [Google AI Studio API Keys](https://aistudio.google.com/apikey) and sign in with your Google account.
2. Click **Create API key** and choose an existing Google Cloud project (or let AI Studio create one for you).
3. Copy the generated key (begins with `AIza...`).
4. Choose your billing tier inside AI Studio:
   - **Free Tier:** Zero upfront cost, strict per-minute / per-day rate limits — great for evaluation and local testing. Note Google's Free Tier terms regarding prompt logging.
   - **Pay-As-You-Go (Recommended for Production):** Click **Set up billing** next to your project in AI Studio to link a Google Cloud billing account for higher rate limits and API privacy guarantees (prompts/outputs are not used to train models).

### Option B: Ollama Cloud (`ollama_...`) & Local Ollama

- **Ollama Cloud (`https://ollama.com/v1`, e.g., `gemma4:31b`):**
  1. Sign in at [Ollama API Keys](https://ollama.com/settings/keys).
  2. Click **Add API Key** and copy the key (begins with `ollama_...`).
- **Local Ollama (`http://127.0.0.1:11434/v1`):**
  - Run Ollama locally on the Odoo host/LAN and point a `llm.provider` (`provider_type = 'ollama'`) to `http://127.0.0.1:11434/v1`. **No API key is required.**

### Option C: OpenAI (`sk-...`) & Anthropic Claude (`sk-ant-...`)

- **OpenAI:** Create a secret key at [platform.openai.com/api-keys](https://platform.openai.com/api-keys) (`sk-...`).
- **Anthropic Claude:** Create an API key at [console.anthropic.com](https://console.anthropic.com/) (`sk-ant-...`).

### Personal BYOK vs. Company Fallback Keys

| Mode | Where It Is Saved | Best For |
| :--- | :--- | :--- |
| **Personal BYOK (Default)** | Encrypted per user in **AI Agents → My AI Settings** (`ai.user.api.key`) | Teams where each staff member uses their own quota/key; strictly isolated per Odoo user. |
| **Company Fallback Key** | Configured by Admin on **AI Agents → Configuration → LLM Providers** with **Allow Company Fallback Key** enabled | Organizations paying centrally via one shared API key (users can still override with a personal key). |

---

## 3. Saving Your Key & Personal Context (`My AI Settings`)

1. Open the **AI Agents** application in Odoo.
2. Click **My AI Settings** in the top navigation bar.
3. Under **Personal API Keys (Multi-Provider BYOK)**:
   - Select the provider pill (**Google Gemini**, **Ollama Cloud**, **OpenAI**, or **Anthropic Claude**).
   - Paste your API key and click **Save Key**.
   - Click **Test Connection** to confirm Odoo can reach the provider live.
   - Keys are Fernet-encrypted at rest (`ansis_ai.encryption_key`) and never returned to the browser.
4. *(Optional)* Scroll to **My User Context (`USER.md`)**:
   - Choose your **Preferred Language** (e.g., `English`, `Chinese`).
   - Add Markdown notes describing your role, preferred currency (e.g., `SGD`), reporting style, or standing preferences.
   - Click **Save Profile** — takes effect on your next message.

---

## 4. Configuring AI Agents *(Managers)*

Opening the **AI Agents** app lands directly on **AI Virtual Agents** (`res.users` where `is_ai_agent = True`).

Click **Odoo Assistant** (or **New** to create a dedicated specialist such as a Finance or Sales Agent) and open the **AI Virtual Agent** tab:

- **Agent Role & LLM Provider:** Assign a role (e.g., *Executive Virtual Assistant*) and bind the provider (`Google Gemini`, `Ollama Cloud`, etc.).
- **Max Execution Steps:** Safety cap on multi-step tool loops per turn (default `6`).
- **`SOUL.md` (Identity & Personality):** Tone, communication style, and ethical guardrails.
- **`AGENTS.md` (Operating Rules):** Hard ERP discipline, escalation rules, and tool usage rules.
- **`REFERENCE.md` (On-Demand Catalog):** Optional long-form SOPs or model cheat sheets. Unlike `SOUL.md` and `AGENTS.md`, `REFERENCE.md` is **never dumped into every prompt** — agents receive a 1-line pointer and load matching sections on demand via `odoo_read_agent_reference`.
- **Assigned Skills & Tools:** Attach read-only ERP tools (auto-run within the asking user's Odoo permissions) and write/action tools (pause for confirmation by default).

---

## 5. Chatting in Odoo Discuss & Quick-Ask

### In Native Odoo Discuss (Primary UX)

- **Start a 1:1 DM:** On the **AI Virtual Agents** list or form, click **Chat in Discuss** — Odoo opens **Discuss** directly into your DM thread with that agent.
- **Mention in Channels:** Type **`@Odoo Assistant`** (or any bot name) inside any group channel to bring it into the conversation.
- **Live Streaming & Attachments:** Attach PDFs, images, CSVs, or plain prompts; the agent streams Markdown replies directly into the message bubble over Odoo `bus.bus`.
- **Inline "Needs You" Approval Cards:** When an agent invokes an approval-gated tool (`approval_required = True`) or asks for clarification:
  - Click **Approve Once**, **Allow for Session**, or **Deny** directly inside the Discuss message card (or click an option chip / type an answer and click **Send Answer**).
  - The card updates live and the agent automatically continues its reply in the same thread.

### Quick-Ask Drawer Anywhere in Odoo (`Alt+Shift+A`)

1. Open any Sales Order, Invoice, Partner, or Task in Odoo.
2. Press **`Alt+Shift+A`** (or click the **AI** icon in the top-right systray).
3. Odoo attaches a **`Viewing: <Record Name>`** chip automatically so you can ask *"Summarize overdue items on this order"* or *"Draft a follow-up note"*.
4. Use **Discuss** in the drawer header to continue in a full Discuss DM thread, or **Workspace** to open **AI Studio**.

### AI Studio & Cost Reporting (`Operations`)

- **AI Agents → Operations → AI Studio:** 3-pane workspace with session sidebar, file/media panel, live persona & tools inspector, and per-session token/cost totals.
- **AI Agents → Operations → Usage Logs (or Reporting):** Detailed `ai.usage.log` List, Pivot, and Graph views breaking down `input_tokens`, `cached_input_tokens`, `output_tokens`, `thought_tokens`, and `estimated_cost_usd` by user, bot, model, provider, session, and ERP record.

---

## 6. Troubleshooting FAQ

- **"AI Provider Key Needed" banner in Discuss:**
  Save your personal key under **AI Agents → My AI Settings**, or ask an administrator to add a key and enable **Allow Company Fallback Key** on **AI Agents → Configuration → LLM Providers**.
- **HTTP `429` / Rate-Limit Errors on Gemini Free Tier:**
  Switch your provider/project in Google AI Studio to Pay-As-You-Go billing, or switch the agent to **Ollama Cloud** (`gemma4:31b`).
- **Agent says it cannot read/edit a record you didn't expect (or vice versa):**
  Every ERP tool runs strictly as **your logged-in Odoo user** (`self.env(user=human_user)`). If you lack Odoo group access to Accounting or HR records, the agent is blocked identically.
- **Why did the agent pause with a yellow card instead of updating the record?**
  Mutating skills (`odoo_create_record`, `odoo_write_record`, `odoo_post_chatter`, `cli_command`, `mcp_tool`) set `approval_required = True` so no ERP write executes without explicit human confirmation.
