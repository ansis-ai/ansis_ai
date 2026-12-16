# Ansis AI: Google ADK Multi-Agent & Multi-Model Runtime (`ansis_ai_adk`)

**Ansis AI ADK** (`18.0.1.0.0`, `LGPL-3`) plugs Google Agent Development Kit (`google-adk`) and `litellm` behind the `ansis_ai_base` `ai.workspace.adapter` boundary (`adapter_code = 'adk'`), preserving the full Conduit OWL 2 workspace experience while unlocking native ADK multi-agent orchestration and LiteLLM multi-provider routing.

## Features
- **Per-Bot Runtime Switch (`res.users.agent_runtime`):** Choose `'native'` (Native Odoo Streamer) or `'adk'` (Google ADK) cleanly per Virtual Agent without rewriting workspace UI components.
- **Multi-Agent Workflows (`adk_workflow_mode` & `adk_sub_agent_ids`):**
  - `single`: Single `LlmAgent` (with optional transfer sub-agents)
  - `sequential`: `SequentialAgent` pipeline
  - `parallel`: `ParallelAgent` fan-out
  - `loop`: `LoopAgent` iterative loop (configurable `adk_max_loop_iterations`)
- **Isolated Multi-Model Factory (`adk_model_factory.py`):**
  - `OdooByokGemini(Gemini)` passes per-user/fallback keys via `client_kwargs={'api_key': ...}` without mutating `os.environ`.
  - `LiteLlm` routes Ollama Cloud (`https://ollama.com/v1`), Local Ollama, OpenAI, Anthropic, and custom OpenAI-compatible gateways uniformly across parent and sub-agents.
- **Odoo-Native ADK Services (`adk_services.py`):**
  - `OdooSessionService(BaseSessionService)`: short-lived `with_env` cursor blocks hydrate `ai.agent.message` history without holding PostgreSQL cursors open across async awaits.
  - `OdooPgVectorMemoryService(BaseMemoryService)` + `OdooMemorySearchTool` (`odoo_memory_search`, toggled via `adk_enable_memory_tool`).
  - `OdooSkillTool(BaseTool)`: bridges any `ai.skill` into ADK while enforcing `before_tool_callback` Needs You approval gates and recording token/USD costs in `ai.usage.log` via `after_model_callback`.

## Dependencies
- `ansis_ai_base`, `ansis_ai_workspace`
- Python: `google-adk`, `litellm`

## Documentation & Support

- **Documentation:** [Google ADK Runtime (`docs/10_GOOGLE_ADK_RUNTIME.md`)](https://ansis-ai.github.io/ansis_ai/10_GOOGLE_ADK_RUNTIME/)
- **Bug Tracker:** Issues are tracked on [GitHub Issues](https://github.com/ansis-ai/ansis_ai/issues).

## Maintainers

- **ANSIS Pte Ltd** — [@lohwswilson](https://github.com/lohwswilson)

## License

Licensed under **LGPL-3** (see [LICENSE](../LICENSE)).
