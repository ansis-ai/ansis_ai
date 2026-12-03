# -*- coding: utf-8 -*-
import logging
from odoo.api import Environment

try:
    from fastapi import APIRouter, Depends, HTTPException, status
    from odoo.addons.fastapi.dependencies import authenticated_env
except ImportError:
    APIRouter = None
    authenticated_env = None

from .schemas import (
    KnowledgeSearchRequest,
    KnowledgeSearchResponse,
    KnowledgeChunkItem,
)

_logger = logging.getLogger(__name__)

if APIRouter:
    knowledge_router = APIRouter(prefix="/ai/knowledge", tags=["AI Knowledge Base"])

    @knowledge_router.post("/search", response_model=KnowledgeSearchResponse, summary="pgvector Semantic Similarity Search")
    def api_knowledge_search(
        payload: KnowledgeSearchRequest,
        env: Environment = Depends(authenticated_env)
    ):
        """
        Perform pgvector cosine similarity search across knowledge base documents.
        """
        if 'ai.knowledge.chunk' not in env:
            raise HTTPException(
                status_code=status.HTTP_501_NOT_IMPLEMENTED,
                detail="Knowledge Base module (ansis_ai_knowledge) is not installed."
            )

        results = env['ai.knowledge.chunk'].similarity_search(
            query_text=payload.query,
            collection_ids=payload.collection_ids,
            limit=payload.limit,
            threshold=payload.threshold
        )

        items = [
            KnowledgeChunkItem(
                id=r['id'],
                title=r['title'],
                content=r['content'],
                source=r.get('source'),
                similarity=r['similarity']
            )
            for r in results
        ]

        return KnowledgeSearchResponse(
            success=True,
            count=len(items),
            results=items
        )
else:
    knowledge_router = None
