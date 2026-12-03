# -*- coding: utf-8 -*-
from odoo import models, fields


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    default_ai_provider_id = fields.Many2one(
        'llm.provider',
        string="Default AI / LLM Provider",
        config_parameter='ansis_ai_agent.default_provider_id',
        help="System-wide default LLM provider for chat completions."
    )
    ai_hermes_gateway_url = fields.Char(
        string="Hermes Gateway Base URL",
        config_parameter='ansis_ai_agent.hermes_gateway_url',
        default="http://localhost:8000/v1",
        help="URL of external Hermes Agent REST Gateway (if using external daemon orchestration)."
    )
    ai_hermes_api_key = fields.Char(
        string="Hermes Gateway API Key",
        config_parameter='ansis_ai_agent.hermes_api_key',
        help="API Key / Secret Token for external Hermes Agent Gateway."
    )
    ai_enable_auto_memory = fields.Boolean(
        string="Enable Automatic Memory Extraction",
        config_parameter='ansis_ai_agent.enable_auto_memory',
        default=True,
        help="Automatically analyze conversation turns and store user facts/preferences in background jobs."
    )
