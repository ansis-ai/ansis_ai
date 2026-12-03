# -*- coding: utf-8 -*-
import logging

_logger = logging.getLogger(__name__)


def post_init_hook(env):
    """
    Executed after module installation.
    1. Attempts to enable pgvector extension in PostgreSQL.
    2. Creates the ai_knowledge_embedding table with vector(1536) column and HNSW index if supported.
    """
    cr = env.cr
    _setup_pgvector_table(cr)


def _setup_pgvector_table(cr):
    """
    Creates pgvector extension and embedding table.
    Gracefully handles environments where pgvector binary is not installed.
    """
    has_vector = False
    try:
        cr.execute("SAVEPOINT check_vector_ext;")
        cr.execute("CREATE EXTENSION IF NOT EXISTS vector;")
        cr.execute("RELEASE SAVEPOINT check_vector_ext;")
        has_vector = True
        _logger.info("Successfully enabled PostgreSQL 'vector' (pgvector) extension.")
    except Exception as e:
        cr.execute("ROLLBACK TO SAVEPOINT check_vector_ext;")
        _logger.warning(
            "PostgreSQL 'vector' extension could not be enabled: %s. "
            "Falling back to standard text/json storage for embeddings.", e
        )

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
            _logger.info("Created ai_knowledge_embedding table with HNSW cosine index.")
        except Exception as e:
            _logger.error("Failed to create ai_knowledge_embedding vector table: %s", e)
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
            _logger.info("Created fallback ai_knowledge_embedding table with embedding_json column.")
        except Exception as e:
            _logger.error("Failed to create fallback ai_knowledge_embedding table: %s", e)


def uninstall_hook(env):
    """Clean up hook when uninstalling module."""
    _logger.info("Uninstalling ansis_ai_knowledge module.")
