# -*- coding: utf-8 -*-
import json
import logging
from odoo import models, fields, api, _

_logger = logging.getLogger(__name__)


class AIAgentSession(models.Model):
    _name = 'ai.agent.session'
    _description = 'AI Agent Conversation Session'
    _order = 'last_activity desc, id desc'

    name = fields.Char(string="Session Title", default="New AI Session", required=True)
    user_id = fields.Many2one(
        'res.users',
        string="Human User",
        required=True,
        index=True,
        default=lambda self: self.env.user
    )
    agent_id = fields.Many2one(
        'res.users',
        string="AI Agent",
        domain=[('is_ai_agent', '=', True)],
        required=True,
        index=True
    )
    channel_id = fields.Many2one(
        'discuss.channel',
        string="Discuss Channel",
        index=True,
        help="Linked Odoo Discuss / Livechat channel."
    )
    company_id = fields.Many2one(
        'res.company',
        string="Company",
        default=lambda self: self.env.company,
        index=True,
    )
    pinned = fields.Boolean(string="Pinned", default=False, index=True)
    archived = fields.Boolean(string="Archived", default=False, index=True)
    adapter_code = fields.Char(
        string="Workspace Adapter",
        default='native',
        index=True,
        help="Backend transport adapter ('native' for Odoo/Gemini, or external host adapter in later phases).",
    )
    external_session_ref = fields.Char(
        string="External Session Ref",
        index=True,
        help="Stores Gemini previous_interaction_id (when store=True) or external Hermes session ID.",
    )
    model_override = fields.Char(
        string="Model Override",
        help="Optional model ID overriding the agent provider's default chat model for this session.",
    )
    enable_web_search = fields.Boolean(
        string="Enable Web Search Grounding",
        default=False,
    )
    active_res_model = fields.Char(string="Active Record Model")
    active_res_id = fields.Integer(string="Active Record ID")
    interrupt_requested = fields.Boolean(
        string="Interrupt Requested",
        default=False,
        help="Cooperative cancellation flag checked during streaming agent turns.",
    )
    skill_grant_ids = fields.One2many(
        'ai.session.skill.grant',
        'session_id',
        string="Session Skill Grants",
    )
    state = fields.Selection([
        ('active', 'Active'),
        ('paused', 'Paused'),
        ('closed', 'Closed'),
    ], string="State", default='active', required=True, index=True)

    message_ids = fields.One2many(
        'ai.agent.message',
        'session_id',
        string="Messages"
    )
    message_count = fields.Integer(string="Message Count", compute='_compute_message_count')

    run_ids = fields.One2many(
        'ai.agent.run',
        'session_id',
        string="Runs / Execution Telemetry"
    )
    run_count = fields.Integer(string="Run Count", compute='_compute_run_count')

    todo_ids = fields.One2many(
        'ai.agent.todo',
        'session_id',
        string="Session Todos"
    )
    todo_count = fields.Integer(string="Todo Count", compute='_compute_todo_count')

    subtask_ids = fields.One2many(
        'ai.agent.subtask',
        'parent_session_id',
        string="Delegated Subtasks"
    )
    subtask_count = fields.Integer(string="Subtask Count", compute='_compute_subtask_count')

    approval_ids = fields.One2many(
        'ai.agent.approval',
        'session_id',
        string="Pending Approvals"
    )
    approval_count = fields.Integer(string="Approval Count", compute='_compute_approval_count')

    usage_log_ids = fields.One2many(
        'ai.usage.log',
        'session_id',
        string="Usage Logs",
    )
    total_tokens_used = fields.Integer(
        string="Total Tokens Used",
        compute='_compute_usage_totals',
    )
    total_cost_usd = fields.Float(
        string="Total Cost (USD)",
        digits=(12, 6),
        compute='_compute_usage_totals',
    )

    last_activity = fields.Datetime(string="Last Activity", default=fields.Datetime.now)

    @api.depends('message_ids')
    def _compute_message_count(self):
        for rec in self:
            rec.message_count = len(rec.message_ids)

    @api.depends('run_ids')
    def _compute_run_count(self):
        for rec in self:
            rec.run_count = len(rec.run_ids)

    @api.depends('todo_ids')
    def _compute_todo_count(self):
        for rec in self:
            rec.todo_count = len(rec.todo_ids)

    @api.depends('subtask_ids')
    def _compute_subtask_count(self):
        for rec in self:
            rec.subtask_count = len(rec.subtask_ids)

    @api.depends('approval_ids')
    def _compute_approval_count(self):
        for rec in self:
            rec.approval_count = len(rec.approval_ids)

    @api.depends('usage_log_ids.total_tokens', 'usage_log_ids.estimated_cost_usd')
    def _compute_usage_totals(self):
        for rec in self:
            rec.total_tokens_used = sum(rec.usage_log_ids.mapped('total_tokens'))
            rec.total_cost_usd = sum(rec.usage_log_ids.mapped('estimated_cost_usd'))

    def get_history(self, limit=30):
        """
        Return conversation history formatted for LLM messages payload.
        """
        self.ensure_one()
        messages = self.env['ai.agent.message'].search([
            ('session_id', '=', self.id)
        ], order='id desc', limit=limit)

        history = []
        for msg in reversed(messages):
            item = {'role': msg.role, 'content': msg.content or ""}
            if msg.role == 'tool' and msg.tool_call_id:
                item['tool_call_id'] = msg.tool_call_id
            if msg.role == 'assistant' and msg.tool_calls_json:
                try:
                    item['tool_calls'] = json.loads(msg.tool_calls_json)
                except Exception:
                    pass
            history.append(item)
        return history

    def append_message(
        self,
        role,
        content,
        tool_call_id=None,
        tool_calls=None,
        user_id=None,
        attachment_ids=None,
        thinking_content=None,
        citations=None,
        metadata=None,
        approval_id=None,
    ):
        """Helper to append a message to this session."""
        self.ensure_one()
        tool_calls_json = ""
        if tool_calls:
            tool_calls_json = json.dumps(tool_calls) if not isinstance(tool_calls, str) else tool_calls

        citations_json = ""
        if citations:
            citations_json = json.dumps(citations) if not isinstance(citations, str) else citations

        metadata_json = ""
        if metadata:
            metadata_json = json.dumps(metadata) if not isinstance(metadata, str) else metadata

        token_count = len(content or "") // 4

        vals = {
            'session_id': self.id,
            'user_id': user_id or self.env.uid,
            'role': role,
            'content': content or "",
            'tool_call_id': tool_call_id,
            'tool_calls_json': tool_calls_json,
            'thinking_content': thinking_content or "",
            'citations_json': citations_json,
            'metadata_json': metadata_json,
            'approval_id': approval_id or False,
            'token_count': token_count,
        }
        if attachment_ids:
            vals['attachment_ids'] = [(6, 0, list(attachment_ids))]

        msg = self.env['ai.agent.message'].create(vals)
        self.last_activity = fields.Datetime.now()
        return msg

    def format_todos_for_injection(self):
        """Format active todo items as markdown block for system prompt injection."""
        self.ensure_one()
        if not self.todo_ids:
            return ""
        lines = []
        for t in self.todo_ids:
            status_icon = {
                'pending': '⏳ [Pending]',
                'in_progress': '🔄 [In Progress]',
                'completed': '✅ [Completed]',
                'cancelled': '❌ [Cancelled]',
            }.get(t.status, '[Pending]')
            lines.append(f"- {status_icon} (`{t.todo_id}`): {t.content}")
        return "## ACTIVE SESSION TASK LIST (TODOS)\n" + "\n".join(lines)
