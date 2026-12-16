This module integrates Google's official `google-genai` SDK (`>= 3.8.0`) and `v1` Interactions API into `ansis_ai_base` (`LGPL-3`).

Key capabilities:

- **Interactions API Streaming (`client.interactions.create(..., stream=True)`):** Live `step.delta` thinking summaries (`thought_summary`) and text streaming, tool calling mapped to `ai.skill`, and Google Search grounding citations.
- **Current Gemini Models & Embeddings:** Supports `gemini-4-hydrogen` (default), `gemini-4-neon`, `gemini-4-carbon`, `gemini-3.5-flash-lite`, and `gemini-embedding-2` (configured with `output_dimensionality=1536` for `pgvector` HNSW compatibility).
- **Configurable Residency (`gemini_store_interactions`):** Defaults to `False` (stateless mode where Odoo owns conversation history); opt-in `True` enables `previous_interaction_id` server-side chaining.
- **Multimodal `ir.attachment` Bridge (`gemini_file_bridge.py`):** Sends PDFs, images, audio, and video inline (<10 MB) or via the Gemini Files API.
- **Shared BYOK & Telemetry:** Reuses `ansis_ai_base`'s Fernet-encrypted `ai.user.api.key`, `llm.model.price`, and `ai.usage.log`.
