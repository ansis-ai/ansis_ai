1. Install Python dependencies `google-adk` and `litellm`.
2. Open **AI Agents → AI Virtual Agents**, select or create a Virtual Agent, and set **Agent Runtime** to **Google ADK (Multi-Agent & LiteLLM)**.
3. Choose an **ADK Workflow Mode** (`Single / Transfer Team`, `Sequential Pipeline`, `Parallel Fan-Out`, or `Iterative Loop`), optionally attach `adk_sub_agent_ids`, and toggle `odoo_memory_search` (`adk_enable_memory_tool`).
4. Chat via native Odoo Discuss (`ansis_ai_discuss`), Quick-Ask (`Alt+Shift+A`), or **AI Agents → Operations → AI Studio** — approvals and token/cost logging work identically across runtimes.
