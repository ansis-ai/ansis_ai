# -*- coding: utf-8 -*-
import logging
from odoo import models, fields, api

_logger = logging.getLogger(__name__)


class ResUsers(models.Model):
    _inherit = 'res.users'

    knowledge_collection_ids = fields.Many2many(
        'ai.knowledge.collection',
        'res_users_ai_knowledge_rel',
        'user_id',
        'collection_id',
        string="Accessible Knowledge Collections",
        help="Knowledge collections this AI Virtual Agent will query and reference during conversations."
    )

    def build_system_prompt(self, human_user, session=None, query_text=""):
        """Extend prompt builder to include pgvector knowledge base chunks if relevant."""
        prompt = super().build_system_prompt(human_user, session=session, query_text=query_text)
        
        if self.knowledge_collection_ids and query_text:
            try:
                coll_ids = self.knowledge_collection_ids.ids
                results = self.env['ai.knowledge.chunk'].similarity_search(
                    query_text=query_text,
                    collection_ids=coll_ids,
                    limit=3,
                    threshold=0.35
                )
                if results:
                    chunk_texts = [f"### {r['title']} (Score: {r['similarity']})\n{r['content']}" for r in results]
                    knowledge_section = "## 6. RELEVANT KNOWLEDGE BASE CONTEXT\n" + "\n\n".join(chunk_texts)
                    prompt += f"\n\n---\n\n{knowledge_section}"
            except Exception as e:
                _logger.warning("Error fetching knowledge chunks in build_system_prompt: %s", e)

        return prompt
