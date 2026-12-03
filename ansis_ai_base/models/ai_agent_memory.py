# -*- coding: utf-8 -*-
import logging
from odoo import models, fields, api, _

_logger = logging.getLogger(__name__)


class AIAgentMemory(models.Model):
    _name = 'ai.agent.memory'
    _description = 'AI Agent Long-Term User Memory & Facts'
    _order = 'importance desc, write_date desc'

    user_id = fields.Many2one(
        'res.users',
        string="Human User",
        required=True,
        ondelete='cascade',
        index=True,
        help="The human user this memory is associated with."
    )
    agent_id = fields.Many2one(
        'res.users',
        string="Learned By Agent",
        domain=[('is_ai_agent', '=', True)],
        ondelete='set null',
        help="Optional AI Agent that learned this memory."
    )
    key = fields.Char(
        string="Topic / Fact Key",
        required=True,
        index=True,
        help="Summary topic or key of the memory (e.g. 'preferred_currency', 'project_name', 'reporting_format')."
    )
    value = fields.Text(
        string="Memory Detail / Fact",
        required=True,
        help="The exact fact, preference, or context learned."
    )
    importance = fields.Float(
        string="Importance (1-10)",
        default=5.0,
        help="Priority/Importance score from 1.0 (trivial) to 10.0 (critical)."
    )
    source_session_id = fields.Many2one(
        'ai.agent.session',
        string="Source Session",
        ondelete='set null'
    )
    active = fields.Boolean(default=True)

    @api.model
    def get_top_memories(self, user, limit=15):
        """Retrieve top active memories for a given user formatted for system prompt injection."""
        memories = self.search([
            ('user_id', '=', user.id),
            ('active', '=', True),
        ], order='importance desc, write_date desc', limit=limit)
        return memories

    @api.model
    def upsert_memory(self, user_id, key, value, importance=5.0, agent_id=None, session_id=None):
        """Insert or update a memory record for a user."""
        existing = self.search([
            ('user_id', '=', user_id),
            ('key', '=', key),
        ], limit=1)
        if existing:
            existing.write({
                'value': value,
                'importance': max(existing.importance, float(importance)),
                'agent_id': agent_id or existing.agent_id.id,
                'source_session_id': session_id or existing.source_session_id.id,
                'active': True,
            })
            return existing
        else:
            return self.create({
                'user_id': user_id,
                'key': key,
                'value': value,
                'importance': float(importance),
                'agent_id': agent_id,
                'source_session_id': session_id,
                'active': True,
            })
