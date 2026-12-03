# -*- coding: utf-8 -*-
from odoo import models, fields, api


class MailMessage(models.Model):
    _inherit = 'mail.message'

    is_ai_agent_reply = fields.Boolean(
        string="Is AI Generated Reply",
        compute='_compute_is_ai_agent_reply',
        store=True,
        help="Flag indicating message was authored by an AI Virtual Agent."
    )

    @api.depends('author_id')
    def _compute_is_ai_agent_reply(self):
        for rec in self:
            if rec.author_id:
                agent = self.env['res.users'].search([
                    ('partner_id', '=', rec.author_id.id),
                    ('is_ai_agent', '=', True)
                ], limit=1)
                rec.is_ai_agent_reply = bool(agent)
            else:
                rec.is_ai_agent_reply = False
