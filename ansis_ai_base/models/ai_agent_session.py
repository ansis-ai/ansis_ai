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

    def append_message(self, role, content, tool_call_id=None, tool_calls=None, user_id=None):
        """Helper to append a message to this session."""
        self.ensure_one()
        tool_calls_json = ""
        if tool_calls:
            tool_calls_json = json.dumps(tool_calls) if not isinstance(tool_calls, str) else tool_calls

        token_count = len(content or "") // 4

        msg = self.env['ai.agent.message'].create({
            'session_id': self.id,
            'user_id': user_id or self.env.uid,
            'role': role,
            'content': content or "",
            'tool_call_id': tool_call_id,
            'tool_calls_json': tool_calls_json,
            'token_count': token_count,
        })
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
