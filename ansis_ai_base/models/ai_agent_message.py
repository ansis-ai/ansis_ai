# -*- coding: utf-8 -*-
from odoo import models, fields, api


class AIAgentMessage(models.Model):
    _name = 'ai.agent.message'
    _description = 'AI Agent Session Message'
    _order = 'id asc'

    session_id = fields.Many2one(
        'ai.agent.session',
        string="Session",
        required=True,
        ondelete='cascade',
        index=True
    )
    user_id = fields.Many2one(
        'res.users',
        string="Sender",
        ondelete='set null'
    )
    role = fields.Selection([
        ('system', 'System Context'),
        ('user', 'Human User'),
        ('assistant', 'AI Assistant'),
        ('tool', 'Tool Execution Result'),
    ], string="Role", required=True, index=True)

    content = fields.Text(string="Message Content")
    tool_call_id = fields.Char(string="Tool Call ID", index=True)
    tool_calls_json = fields.Text(string="Tool Calls (JSON)")
    token_count = fields.Integer(string="Estimated Tokens", default=0)
