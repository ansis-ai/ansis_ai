# -*- coding: utf-8 -*-
from odoo import models, fields, api, _


class AIAgentTodo(models.Model):
    _name = 'ai.agent.todo'
    _description = 'AI Agent Session Task & Todo Planning'
    _order = 'sequence, id asc'

    session_id = fields.Many2one(
        'ai.agent.session',
        string="Session",
        required=True,
        ondelete='cascade',
        index=True
    )
    sequence = fields.Integer(string="Priority / Order", default=10)
    todo_id = fields.Char(string="Task ID", required=True, help="Short unique ID (e.g. task_1, check_inv)")
    content = fields.Text(string="Task Description", required=True)
    status = fields.Selection([
        ('pending', 'Pending'),
        ('in_progress', 'In Progress'),
        ('completed', 'Completed'),
        ('cancelled', 'Cancelled'),
    ], string="Status", default='pending', required=True, index=True)
    res_model = fields.Char(string="Related Model", index=True)
    res_id = fields.Integer(string="Related Record ID")
    priority = fields.Selection([
        ('0', 'Low'),
        ('1', 'Normal'),
        ('2', 'High'),
        ('3', 'Urgent'),
    ], string="Priority", default='1')
    assignee_agent_id = fields.Many2one(
        'res.users',
        string="Assigned Agent",
        domain=[('is_ai_agent', '=', True)],
    )
    block_reason = fields.Text(string="Blocked Reason / Question")
    usage_log_ids = fields.One2many('ai.usage.log', 'todo_id', string="Usage Logs")
    total_tokens_used = fields.Integer(string="Task Tokens Used", compute='_compute_usage_totals')
    total_cost_usd = fields.Float(string="Task Cost (USD)", digits=(12, 6), compute='_compute_usage_totals')

    @api.depends('usage_log_ids.total_tokens', 'usage_log_ids.estimated_cost_usd')
    def _compute_usage_totals(self):
        for rec in self:
            rec.total_tokens_used = sum(rec.usage_log_ids.mapped('total_tokens'))
            rec.total_cost_usd = sum(rec.usage_log_ids.mapped('estimated_cost_usd'))

    @api.model
    def sync_session_todos(self, session_id, todos_list, merge=False):
        """
        Sync todo items for a session (Hermes TodoStore logic).
        """
        session = self.env['ai.agent.session'].browse(session_id).exists()
        if not session:
            return []

        if not merge:
            session.todo_ids.unlink()
            created_records = []
            for seq, item in enumerate(todos_list, 1):
                tid = str(item.get('id') or f"task_{seq}")
                content = str(item.get('content', '')).strip()
                status = item.get('status', 'pending')
                if status not in ('pending', 'in_progress', 'completed', 'cancelled'):
                    status = 'pending'
                if content:
                    rec = self.create({
                        'session_id': session.id,
                        'sequence': seq * 10,
                        'todo_id': tid,
                        'content': content,
                        'status': status,
                    })
                    created_records.append(rec)
            return self._format_todos_for_return(session.todo_ids)
        else:
            existing_map = {t.todo_id: t for t in session.todo_ids}
            seq = len(session.todo_ids) * 10
            for item in todos_list:
                tid = str(item.get('id', '')).strip()
                if not tid:
                    continue
                content = item.get('content')
                status = item.get('status')

                if tid in existing_map:
                    vals = {}
                    if content:
                        vals['content'] = str(content).strip()
                    if status and status in ('pending', 'in_progress', 'completed', 'cancelled'):
                        vals['status'] = status
                    if vals:
                        existing_map[tid].write(vals)
                else:
                    seq += 10
                    self.create({
                        'session_id': session.id,
                        'sequence': seq,
                        'todo_id': tid,
                        'content': str(content or '').strip(),
                        'status': status if status in ('pending', 'in_progress', 'completed', 'cancelled') else 'pending',
                    })
            return self._format_todos_for_return(session.todo_ids)

    @api.model
    def _format_todos_for_return(self, todo_records):
        return [
            {
                'id': t.todo_id,
                'content': t.content,
                'status': t.status,
            }
            for t in todo_records
        ]
