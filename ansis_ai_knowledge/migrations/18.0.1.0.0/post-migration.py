# -*- coding: utf-8 -*-
import logging

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    """
    Post-migration script for version 18.0.1.0.0.
    Ensures pgvector extension is created and embedding table has HNSW index.
    """
    _logger.info("Running post-migration for ansis_ai_knowledge 18.0.1.0.0")

    has_vector = False
    try:
        cr.execute("CREATE EXTENSION IF NOT EXISTS vector;")
        has_vector = True
        _logger.info("Migration: PostgreSQL vector extension enabled.")
    except Exception as e:
        _logger.warning("Migration: Could not enable vector extension (%s). Using fallback json column.", e)

    if has_vector:
        try:
            cr.execute("""
                CREATE TABLE IF NOT EXISTS ai_knowledge_embedding (
                    id SERIAL PRIMARY KEY,
                    chunk_id INTEGER NOT NULL REFERENCES ai_knowledge_chunk(id) ON DELETE CASCADE,
                    embedding vector(1536),
                    created_at TIMESTAMP WITHOUT TIME ZONE DEFAULT (NOW() AT TIME ZONE 'utc')
                );
            """)
            cr.execute("""
                CREATE INDEX IF NOT EXISTS ai_knowledge_embedding_hnsw_idx 
                ON ai_knowledge_embedding USING hnsw (embedding vector_cosine_ops);
            """)
            cr.execute("""
                CREATE UNIQUE INDEX IF NOT EXISTS ai_knowledge_embedding_chunk_uniq_idx 
                ON ai_knowledge_embedding (chunk_id);
            """)
            _logger.info("Migration: Created ai_knowledge_embedding table with HNSW index.")
        except Exception as e:
            _logger.error("Migration: Error setting up vector table: %s", e)
    else:
        try:
            cr.execute("""
                CREATE TABLE IF NOT EXISTS ai_knowledge_embedding (
                    id SERIAL PRIMARY KEY,
                    chunk_id INTEGER NOT NULL REFERENCES ai_knowledge_chunk(id) ON DELETE CASCADE,
                    embedding_json TEXT,
                    created_at TIMESTAMP WITHOUT TIME ZONE DEFAULT (NOW() AT TIME ZONE 'utc')
                );
            """)
            cr.execute("""
                CREATE UNIQUE INDEX IF NOT EXISTS ai_knowledge_embedding_chunk_uniq_idx 
                ON ai_knowledge_embedding (chunk_id);
            """)
            _logger.info("Migration: Created fallback ai_knowledge_embedding table.")
        except Exception as e:
            _logger.error("Migration: Error setting up fallback table: %s", e)
