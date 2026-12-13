# -*- coding: utf-8 -*-
import logging

_logger = logging.getLogger(__name__)


def post_init_hook(env):
    """Initialize pgvector extension and ai_agent_memory_embedding table if available."""
    ensure_memory_vector_table(env.cr)


def ensure_memory_vector_table(cr):
    """Create pgvector extension + HNSW memory table safely using Odoo savepoints."""
    has_vector = False
    try:
        with cr.savepoint():
            cr.execute("CREATE EXTENSION IF NOT EXISTS vector;")
            has_vector = True
    except Exception as exc:
        _logger.warning("pgvector extension unavailable for ai.agent.memory (%s); using JSON fallback.", exc)

    if has_vector:
        with cr.savepoint():
            cr.execute("""
                CREATE TABLE IF NOT EXISTS ai_agent_memory_embedding (
                    id SERIAL PRIMARY KEY,
                    memory_id INTEGER NOT NULL UNIQUE REFERENCES ai_agent_memory(id) ON DELETE CASCADE,
                    embedding vector(1536),
                    embedding_json TEXT,
                    created_at TIMESTAMP WITHOUT TIME ZONE DEFAULT (NOW() AT TIME ZONE 'utc')
                );
            """)
            cr.execute("""
                CREATE INDEX IF NOT EXISTS ai_agent_memory_embedding_hnsw_idx
                ON ai_agent_memory_embedding USING hnsw (embedding vector_cosine_ops);
            """)
    else:
        with cr.savepoint():
            cr.execute("""
                CREATE TABLE IF NOT EXISTS ai_agent_memory_embedding (
                    id SERIAL PRIMARY KEY,
                    memory_id INTEGER NOT NULL UNIQUE REFERENCES ai_agent_memory(id) ON DELETE CASCADE,
                    embedding_json TEXT,
                    created_at TIMESTAMP WITHOUT TIME ZONE DEFAULT (NOW() AT TIME ZONE 'utc')
                );
            """)
    return has_vector
