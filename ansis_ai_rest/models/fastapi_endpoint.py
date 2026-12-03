# -*- coding: utf-8 -*-
import logging
from odoo import models, fields

_logger = logging.getLogger(__name__)


class FastapiEndpoint(models.Model):
    _inherit = 'fastapi.endpoint'

    app = fields.Selection(
        selection_add=[('ansis_ai', 'Ansis AI Virtual Agents API')],
        ondelete={'ansis_ai': 'cascade'},
    )

    def _get_fastapi_routers(self):
        routers = super()._get_fastapi_routers()
        if self.app == 'ansis_ai':
            from ..routers.agent_router import agent_router
            from ..routers.knowledge_router import knowledge_router
            if agent_router:
                routers.append(agent_router)
            if knowledge_router:
                routers.append(knowledge_router)
        return routers
