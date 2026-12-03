# Ansis AI Agent: pgvector Knowledge Base (`ansis_ai_knowledge`)

**Ansis AI Knowledge** provides enterprise vector knowledge base and retrieval-augmented generation (RAG) capabilities for AI Virtual Users in Odoo 18.

## Features
- **pgvector HNSW Cosine Indexing**: 1536-dimensional vector search with high-speed HNSW index.
- **Knowledge Collections & Chunks**: Hierarchical document chunk storage.
- **Asynchronous Embeddings**: Non-blocking embedding generation powered by `queue_job`.
- **RAG Semantic Search Tool (`odoo_knowledge_search`)**: Built-in tool for agents to dynamically search documents.
- **Automatic Fallback**: Pure Python cosine similarity calculation if PostgreSQL pgvector extension is not installed.

## Dependencies
- `ansis_ai_base`
