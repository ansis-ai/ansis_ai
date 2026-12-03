# -*- coding: utf-8 -*-
import json
import logging
from odoo.addons.component.core import Component

_logger = logging.getLogger(__name__)


class AIKnowledgeRestService(Component):
    _inherit = 'base.rest.service'
    _name = 'ai.knowledge.rest.service'
    _description = 'AI Knowledge Base REST Service (OCA base_rest)'
    _usage = 'ai-knowledge'
    _collection_name = 'ai.agent.services'

    def search(self, **params):
        """
        POST /api/ai-knowledge/search
        Performs semantic vector search across knowledge base chunks.
        """
        query = params.get('query')
        collection_ids = params.get('collection_ids')
        limit = int(params.get('limit', 5))
        threshold = float(params.get('threshold', 0.3))

        if not query:
            return {'success': False, 'error': 'query parameter is required.'}

        if 'ai.knowledge.chunk' not in self.env:
            return {'success': False, 'error': 'Knowledge base module (ansis_ai_knowledge) is not installed.'}

        results = self.env['ai.knowledge.chunk'].similarity_search(
            query_text=query,
            collection_ids=collection_ids,
            limit=limit,
            threshold=threshold
        )
        return {
            'success': True,
            'count': len(results),
            'results': results,
        }
