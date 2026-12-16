This module plugs Google Agent Development Kit (`google-adk`) and `litellm` behind `ansis_ai_base`'s `ai.workspace.adapter` boundary (`adapter_code = 'adk'`), unlocking multi-agent orchestration and unified LiteLLM multi-provider routing while preserving the Odoo Workspace and Discuss UX.

Key capabilities:

- **Per-Agent Runtime Selection (`res.users.agent_runtime`):** Switch individual AI Virtual Agents cleanly between `'native'` and `'adk'`.
- **Multi-Agent Orchestration (`adk_workflow_mode`):** Supports `single` (`LlmAgent` with optional transfer sub-agents), `sequential` (`SequentialAgent`), `parallel` (`ParallelAgent`), and `loop` (`LoopAgent` with `adk_max_loop_iterations`).
- **Isolated Multi-Model Factory (`adk_model_factory.py`):** `OdooByokGemini(Gemini)` injects per-user keys without mutating `os.environ`, and `LiteLlm` routes Ollama Cloud (`https://ollama.com/v1`), Local Ollama, OpenAI, Anthropic, and custom OpenAI-compatible gateways.
- **Odoo-Native ADK Services (`adk_services.py`):** Short-lived cursor `OdooSessionService`, `pgvector`-backed `OdooPgVectorMemoryService` (`odoo_memory_search`), `OdooSkillTool` with `before_tool_callback` Needs You approval gating, and `after_model_callback` `ai.usage.log` attribution.
