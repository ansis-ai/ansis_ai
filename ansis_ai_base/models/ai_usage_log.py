# -*- coding: utf-8 -*-
from odoo import api, fields, models


class AIUsageLog(models.Model):
    _name = 'ai.usage.log'
    _description = 'AI LLM Token & Cost Telemetry Log'
    _order = 'id desc'

    user_id = fields.Many2one('res.users', string="Human User", required=True, index=True, ondelete='cascade')
    company_id = fields.Many2one('res.company', string="Company", index=True, default=lambda self: self.env.company)
    agent_id = fields.Many2one('res.users', string="AI Agent", index=True, ondelete='set null')
    session_id = fields.Many2one('ai.agent.session', string="Session", index=True, ondelete='set null')
    message_id = fields.Many2one('ai.agent.message', string="Message", index=True, ondelete='set null')
    todo_id = fields.Many2one('ai.agent.todo', string="Task / Todo", index=True, ondelete='set null')
    subtask_id = fields.Many2one('ai.agent.subtask', string="Subtask", index=True, ondelete='set null')
    cron_id = fields.Many2one('ai.agent.cron', string="Scheduled Job", index=True, ondelete='set null')
    res_model = fields.Char(string="Related Model", index=True)
    res_id = fields.Integer(string="Related Record ID", index=True)

    provider_id = fields.Many2one('llm.provider', string="Provider", ondelete='set null')
    provider_type = fields.Char(string="Provider Type", index=True)
    model_name = fields.Char(string="Model", required=True, index=True)
    billing_mode = fields.Selection([
        ('per_token', 'Per Token'),
        ('subscription', 'Subscription'),
        ('free_local', 'Local / Free'),
    ], string="Billing Mode", default='per_token')

    input_tokens = fields.Integer(string="Input Tokens", default=0)
    cached_input_tokens = fields.Integer(string="Cached Tokens", default=0)
    output_tokens = fields.Integer(string="Output Tokens", default=0)
    thought_tokens = fields.Integer(string="Thought Tokens", default=0)
    total_tokens = fields.Integer(string="Total Tokens", default=0)
    estimated_cost_usd = fields.Float(string="Est. Cost (USD)", digits=(12, 6), default=0.0)
    duration_ms = fields.Integer(string="Duration (ms)", default=0)

    @api.model
    def record_usage(
        self,
        user_id,
        model_name,
        input_tokens=0,
        cached_input_tokens=0,
        output_tokens=0,
        thought_tokens=0,
        total_tokens=0,
        session_id=False,
        message_id=False,
        todo_id=False,
        subtask_id=False,
        cron_id=False,
        res_model='',
        res_id=0,
        agent_id=False,
        provider_id=False,
        provider_type='',
        company_id=False,
        duration_ms=0,
    ):
        in_tok = int(input_tokens or 0)
        cached_tok = int(cached_input_tokens or 0)
        out_tok = int(output_tokens or 0)
        th_tok = int(thought_tokens or 0)
        tot_tok = int(total_tokens or (in_tok + out_tok + th_tok))

        p_type = provider_type
        if not p_type and provider_id:
            prov = self.env['llm.provider'].sudo().browse(provider_id).exists()
            p_type = prov.provider_type if prov else ''

        cost, billing_mode = self.env['llm.model.price'].compute_cost_usd(
            provider_type=p_type,
            model_name=model_name,
            input_tokens=in_tok,
            cached_input_tokens=cached_tok,
            output_tokens=out_tok,
            thought_tokens=th_tok,
        )

        rec = self.sudo().create({
            'user_id': user_id,
            'company_id': company_id or self.env.company.id,
            'agent_id': agent_id or False,
            'session_id': session_id or False,
            'message_id': message_id or False,
            'todo_id': todo_id or False,
            'subtask_id': subtask_id or False,
            'cron_id': cron_id or False,
            'res_model': res_model or '',
            'res_id': int(res_id or 0),
            'provider_id': provider_id or False,
            'provider_type': p_type or '',
            'model_name': model_name or 'default',
            'billing_mode': billing_mode,
            'input_tokens': in_tok,
            'cached_input_tokens': cached_tok,
            'output_tokens': out_tok,
            'thought_tokens': th_tok,
            'total_tokens': tot_tok,
            'estimated_cost_usd': cost,
            'duration_ms': int(duration_ms or 0),
        })

        if message_id:
            msg = self.env['ai.agent.message'].sudo().browse(int(message_id)).exists()
            if msg:
                msg.write({
                    'input_tokens': in_tok,
                    'output_tokens': out_tok,
                    'thought_tokens': th_tok,
                    'token_count': tot_tok,
                    'estimated_cost_usd': cost,
                    'duration_ms': int(duration_ms or 0),
                    'model_name': model_name or '',
                })
        return rec
