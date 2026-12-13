# pgvector Memory & Knowledge RAG (`1536`-Dim HNSW)

The ANSIS AI Suite uses PostgreSQL **`pgvector`** (`vector(1536)` + HNSW cosine index) in **two complementary layers**:

1. **Per-User Long-Term Agent Memory (`ansis_ai_base` → `ai.agent.memory`):** Conversational facts, user preferences, decisions, and session episodes recalled semantically via `recall_for_prompt()`.
2. **Enterprise Knowledge Base RAG (`ansis_ai_knowledge` → `ai.knowledge.chunk`):** SOPs, manuals, HR policies, and FAQs searched dynamically via `odoo_knowledge_search`.

---

## 1. Per-User Semantic Memory (`ai.agent.memory`)

- `ansis_ai_base/hooks.py` (`post_init_hook` + `ensure_memory_vector_table`) provisions `ai_agent_memory_embedding` (`memory_id`, `embedding vector(1536)`, `embedding_json text`) with an HNSW index (`vector_cosine_ops`) inside `with cr.savepoint():`.
- Whenever an agent or user stores or updates a fact (`ai.agent.memory.upsert_memory`), `compute_embedding()` generates a 1536-dimension vector via the configured provider (`gemini-embedding-2` passes `config={'output_dimensionality': 1536}`).
- `semantic_search()` and `recall_for_prompt()` merge top high-importance pinned memories with native `pgvector` `<=>` cosine matches for the active user prompt—and gracefully fall back to pure-Python cosine over `embedding_json`, then keyword search, if `pgvector` or an embedding key is unavailable.

---

## 2. Knowledge Collections & Chunks (`ai.knowledge.chunk`)

- Store internal SOPs, product manuals, HR policies, and customer FAQs structured into indexed **`ai.knowledge.chunk`** records in `ansis_ai_knowledge`.
- Attach knowledge collections directly to specific **Agent Roles** or **AI Users** (`res.users`) so each assistant searches only relevant domain documentation.
- Uploading or editing knowledge documents dispatches non-blocking embedding jobs onto `queue_job`, using the same `1536`-dim `pgvector` HNSW + pure-Python cosine fallback design.

---

## 3. Built-In Memory & Knowledge Tools

- **`odoo_manage_memory`** (`ansis_ai_base`): Allows agents to `save`, `semantic_search`, `list`, and `forget` typed user memories (`fact`, `preference`, `decision`, `policy`, `episode`).
- **`odoo_knowledge_search`** (`ansis_ai_knowledge`): Allows agents in Workspace, Discuss, or FastAPI calls to retrieve relevant company knowledge snippets before answering.
