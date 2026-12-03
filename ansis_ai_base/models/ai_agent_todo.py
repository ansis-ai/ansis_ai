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
