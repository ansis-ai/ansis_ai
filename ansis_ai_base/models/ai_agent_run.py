# -*- coding: utf-8 -*-
from odoo import models, fields, api


class AIAgentRun(models.Model):
    _name = 'ai.agent.run'
    _description = 'AI Agent Execution Run & Telemetry'
    _order = 'id desc'

    session_id = fields.Many2one('ai.agent.session', string="Session", ondelete='cascade', index=True)
    agent_id = fields.Many2one('res.users', string="AI Agent", domain=[('is_ai_agent', '=', True)], index=True)
    human_user_id = fields.Many2one('res.users', string="Human User", index=True)

    status = fields.Selection([
        ('pending', 'Pending'),
        ('running', 'Running'),
        ('completed', 'Completed'),
        ('failed', 'Failed'),
        ('cancelled', 'Cancelled'),
    ], string="Status", default='pending', required=True, index=True)

    steps = fields.Integer(string="Execution Steps", default=0)
    prompt_tokens = fields.Integer(string="Prompt Tokens", default=0)
    completion_tokens = fields.Integer(string="Completion Tokens", default=0)
    total_tokens = fields.Integer(string="Total Tokens", default=0)
    duration = fields.Float(string="Duration (seconds)", default=0.0)

    log_ids = fields.One2many('ai.agent.run.log', 'run_id', string="Step Logs")
    error_message = fields.Text(string="Error Details")

    def add_step_log(self, step_number, step_type, input_data="", output_data="", duration=0.0):
        """Helper to append an execution step log."""
        self.ensure_one()
        return self.env['ai.agent.run.log'].create({
            'run_id': self.id,
            'step_number': step_number,
            'step_type': step_type,
            'input_data': str(input_data),
            'output_data': str(output_data),
            'duration': duration,
        })


class AIAgentRunLog(models.Model):
    _name = 'ai.agent.run.log'
    _description = 'AI Agent Step Execution Log'
    _order = 'run_id, step_number asc, id asc'

    run_id = fields.Many2one('ai.agent.run', string="Run", required=True, ondelete='cascade', index=True)
    step_number = fields.Integer(string="Step #", default=1)
    step_type = fields.Selection([
        ('system_prompt', 'System Prompt Synthesis'),
        ('llm_call', 'LLM Chat Call'),
        ('tool_call', 'Tool / Skill Call'),
        ('knowledge_search', 'Knowledge Base Search'),
        ('reply', 'Channel / Chat Reply'),
    ], string="Step Type", required=True)

    input_data = fields.Text(string="Input Data / Payload")
    output_data = fields.Text(string="Output Data / Result")
    duration = fields.Float(string="Step Duration (s)", default=0.0)
    timestamp = fields.Datetime(string="Timestamp", default=fields.Datetime.now)
