# -*- coding: utf-8 -*-
from odoo import models, _

from .ai_discuss_runner import get_or_open_dm_channel


class ResUsers(models.Model):
    _inherit = 'res.users'

    def action_open_discuss_chat(self):
        """Open a 1:1 Odoo Discuss DM thread with this AI Virtual Agent."""
        self.ensure_one()
        channel, _session = get_or_open_dm_channel(self.env, self.env.user, self)
        active_ref = f'discuss.channel_{channel.id}'
        return {
            'type': 'ir.actions.client',
            'tag': 'mail.action_discuss',
            'context': {
                'active_id': active_ref,
            },
            'params': {
                'active_id': active_ref,
            },
        }
