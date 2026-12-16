This module provides enterprise vector Knowledge Base storage and Retrieval-Augmented Generation (RAG) for AI Virtual Users in Odoo 18.0 Community (`LGPL-3`).

Key capabilities:

- **Knowledge Collections & Chunks (`ai.knowledge.collection`, `ai.knowledge.chunk`):** Organize SOPs, policies, manuals, and FAQs, or extract chunks from Odoo attachments.
- **PostgreSQL `pgvector` HNSW Indexing:** Creates a 1536-dimensional `ai_knowledge_embedding` vector table and HNSW cosine similarity index (`hooks.py`), with automatic pure-Python cosine similarity fallback when `pgvector` is absent.
- **Asynchronous Embedding Generation:** Computes embeddings cleanly in background `queue_job` tasks.
- **Built-in Agent RAG Tool (`odoo_knowledge_search`):** Lets AI Virtual Agents dynamically search relevant knowledge chunks during conversations.
