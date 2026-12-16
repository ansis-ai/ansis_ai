# Ansis AI: Google Gemini Engine (`ansis_ai_gemini`)

**Ansis AI Gemini** integrates Google's official `google-genai` SDK (`from google import genai`) and `v1` Interactions API into `ansis_ai_base` (`LGPL-3`, Odoo 18.0 Community).

## Features
- **Interactions API Streaming (`client.interactions.create(..., stream=True)`):** Supports thinking traces (`thought_summary`), text deltas, tool/function calling, and Google Search grounding citations.
- **Current Gemini Models:** `gemini-4-hydrogen` (default), `gemini-4-neon`, `gemini-4-carbon`, `gemini-3.5-flash-lite`, and `gemini-embedding-2` (forced to `output_dimensionality=1536` for `pgvector` HNSW compatibility).
- **Configurable Residency (`gemini_store_interactions`):** Defaults to `False` (stateless: Odoo owns conversation history); opt-in `True` chains `previous_interaction_id`.
- **Multimodal `ir.attachment` Bridge (`gemini_file_bridge.py`):** Sends PDFs, images, audio, and video inline (<10 MB) or via the Gemini Files API.
- **Shared BYOK & Attribution:** Inherits `ansis_ai_base`'s Fernet-encrypted `ai.user.api.key` vault, `llm.model.price`, and `ai.usage.log` cost accounting.

## Dependencies
- `ansis_ai_base`
- Python: `google-genai >= 3.8.0`

## Documentation & Support

- **Documentation:** [Conduit Workspace & Gemini Provider (`docs/09_CONDUIT_WORKSPACE_AND_PROVIDERS.md`)](https://ansis-ai.github.io/ansis_ai/09_CONDUIT_WORKSPACE_AND_PROVIDERS/) · [User Guide & API Keys (`docs/11_USER_GUIDE_AND_API_KEYS.md`)](https://ansis-ai.github.io/ansis_ai/11_USER_GUIDE_AND_API_KEYS/)
- **Bug Tracker:** Issues are tracked on [GitHub Issues](https://github.com/ansis-ai/ansis_ai/issues).

## Maintainers

- **ANSIS Pte Ltd** — [@lohwswilson](https://github.com/lohwswilson)

## License

Licensed under **LGPL-3** (see [LICENSE](../LICENSE)).
