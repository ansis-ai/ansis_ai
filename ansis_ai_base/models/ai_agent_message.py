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
    input_tokens = fields.Integer(string="Input Tokens", default=0)
    output_tokens = fields.Integer(string="Output Tokens", default=0)
    thought_tokens = fields.Integer(string="Thought Tokens", default=0)
    token_count = fields.Integer(string="Total / Estimated Tokens", default=0)
    estimated_cost_usd = fields.Float(string="Est. Cost (USD)", digits=(12, 6), default=0.0)
    duration_ms = fields.Integer(string="Duration (ms)", default=0)
    model_name = fields.Char(string="Model Used")
    attachment_ids = fields.Many2many(
        'ir.attachment',
        'ai_agent_message_attachment_rel',
        'message_id',
        'attachment_id',
        string="Attachments",
    )
    thinking_content = fields.Text(string="Thinking Trace")
    citations_json = fields.Text(string="Citations (JSON)")
    metadata_json = fields.Text(string="Metadata (JSON)")
    approval_id = fields.Many2one(
        'ai.agent.approval',
        string="Linked Approval Request",
        ondelete='set null',
        index=True,
    )
