# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.addons.mail.tools.discuss import Store


class MailMessage(models.Model):
    _inherit = 'mail.message'

    is_ai_agent_reply = fields.Boolean(
        string="Is AI Generated Reply",
        compute='_compute_is_ai_agent_reply',
        store=True,
        help="Flag indicating message was authored by an AI Virtual Agent.",
    )
    ai_session_id = fields.Many2one(
        'ai.agent.session',
        string="AI Session",
        ondelete='set null',
        index=True,
    )
    ai_approval_id = fields.Many2one(
        'ai.agent.approval',
        string="AI Approval Request",
        ondelete='set null',
        index=True,
    )

    @api.depends('author_id', 'author_id.user_ids.is_ai_agent')
    def _compute_is_ai_agent_reply(self):
        for msg in self:
            msg.is_ai_agent_reply = bool(
                msg.author_id and any(u.is_ai_agent for u in msg.author_id.user_ids)
            )

    def _is_empty(self):
        return super()._is_empty() and not self.ai_approval_id

    def _to_store(self, store: Store, /, *, fields=None, **kwargs):
        super()._to_store(store, fields=fields, **kwargs)
        adapter = self.env['ai.workspace.adapter']
        for message in self.sudo():
            if message.ai_approval_id:
                store.add(message, {'ai_approval': adapter._serialize_approval(message.ai_approval_id)})
            elif message.ai_session_id or message.is_ai_agent_reply:
                store.add(message, {'ai_approval': None})
