# -*- coding: utf-8 -*-
from odoo import api, fields, models


class LLMModelPrice(models.Model):
    _name = 'llm.model.price'
    _description = 'LLM Model Pricing & Billing Mode'
    _order = 'provider_type, model_name, effective_from desc, id desc'

    name = fields.Char(string="Label", required=True)
    provider_type = fields.Selection([
        ('gemini', 'Google Gemini'),
        ('ollama', 'Ollama Cloud / Local'),
        ('openai', 'OpenAI'),
        ('anthropic', 'Anthropic Claude'),
        ('generic_openai', 'OpenAI-Compatible'),
        ('hermes', 'Hermes Gateway'),
    ], string="Provider Type", required=True, index=True)
    model_name = fields.Char(string="Model ID", required=True, index=True)
    billing_mode = fields.Selection([
        ('per_token', 'Pay-As-You-Go (Per Token)'),
        ('subscription', 'Flat Subscription (Tokens Tracked, $0 Marginal)'),
        ('free_local', 'Local / Self-Hosted ($0)'),
    ], string="Billing Mode", default='per_token', required=True)

    input_cost_per_1m = fields.Float(string="Input Cost ($ / 1M tok)", digits=(10, 4), default=0.0)
    cached_input_cost_per_1m = fields.Float(string="Cached Input Cost ($ / 1M tok)", digits=(10, 4), default=0.0)
    output_cost_per_1m = fields.Float(string="Output Cost ($ / 1M tok)", digits=(10, 4), default=0.0)
    effective_from = fields.Date(string="Effective From", default=fields.Date.context_today)
    active = fields.Boolean(default=True)

    @api.model
    def compute_cost_usd(
        self,
        provider_type,
        model_name,
        input_tokens=0,
        cached_input_tokens=0,
        output_tokens=0,
        thought_tokens=0,
    ):
        """
        Compute USD cost and billing mode for a model call.
        Matches exact (provider_type, model_name), then model_name across providers.
        """
        rec = self.sudo().search([
            ('active', '=', True),
            ('provider_type', '=', provider_type or ''),
            ('model_name', '=', model_name or ''),
        ], order='effective_from desc, id desc', limit=1)
        if not rec and model_name:
            rec = self.sudo().search([
                ('active', '=', True),
                ('model_name', '=', model_name),
            ], order='effective_from desc, id desc', limit=1)

        if not rec:
            if provider_type == 'ollama':
                return 0.0, 'subscription'
            if provider_type == 'hermes':
                return 0.0, 'free_local'
            return 0.0, 'per_token'

        if rec.billing_mode in ('subscription', 'free_local'):
            return 0.0, rec.billing_mode

        in_tok = max(int(input_tokens or 0) - int(cached_input_tokens or 0), 0)
        cached_tok = int(cached_input_tokens or 0)
        out_tok = int(output_tokens or 0) + int(thought_tokens or 0)

        cost = (
            (in_tok / 1_000_000.0) * (rec.input_cost_per_1m or 0.0)
            + (cached_tok / 1_000_000.0) * (rec.cached_input_cost_per_1m or 0.0)
            + (out_tok / 1_000_000.0) * (rec.output_cost_per_1m or 0.0)
        )
        return round(cost, 6), rec.billing_mode
