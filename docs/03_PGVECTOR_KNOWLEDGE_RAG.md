# pgvector Knowledge Base (RAG & Semantic Search)

Provided by **`ansis_ai_knowledge`**, this module adds Retrieval-Augmented Generation (RAG) and semantic document search to every AI Virtual User.

---

## 1. Knowledge Collections & Chunks (`ai.knowledge.chunk`)

- Store internal SOPs, product manuals, HR policies, and customer FAQs structured into indexed **`ai.knowledge.chunk`** records.
- Attach knowledge collections directly to specific **Agent Roles** or **AI Users** (`res.users`) so each assistant searches only relevant domain documentation.

---

## 2. Vector Embeddings & Indexing

- **PostgreSQL `pgvector` HNSW Index:** `hooks.py` (`post_init_hook`) and `migrations/18.0.1.0.0/post-migration.py` configure native **`1536`-dimension** vector storage with HNSW cosine similarity indexing for sub-millisecond nearest-neighbor retrieval.
- **Asynchronous Embedding Generation:** Uploading or editing knowledge documents dispatches non-blocking embedding jobs onto `queue_job`.
- **Automatic Pure-Python Fallback:** On PostgreSQL instances without the `pgvector` extension compiled, search gracefully computes exact cosine similarity in Python against stored JSON embedding arrays.

---

## 3. Built-In Agent Skill (`odoo_knowledge_search`)

`ansis_ai_knowledge` registers `odoo_knowledge_search` in `data/ai_skill_data.xml`, allowing AI agents in Discuss, sessions, or FastAPI calls to query company knowledge dynamically before composing responses.
