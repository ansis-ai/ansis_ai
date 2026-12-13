# -*- coding: utf-8 -*-
from odoo import api, models
from .adk_runner import stream_adk_turn_events


class AIWorkspaceAdapterADK(models.AbstractModel):
    _inherit = 'ai.workspace.adapter'

    @api.model
    def _get_adapter_handlers(self):
        handlers = super()._get_adapter_handlers()
        handlers['adk'] = self
        return handlers

    @api.model
    def _get_agent_adapter_code(self, agent):
        if agent and getattr(agent, 'agent_runtime', 'native') == 'adk':
            return 'adk'
        return super()._get_agent_adapter_code(agent)

    @api.model
    def _get_stream_callable(self, adapter_code='native'):
        if adapter_code == 'adk':
            return stream_adk_turn_events
        return super()._get_stream_callable(adapter_code=adapter_code)
