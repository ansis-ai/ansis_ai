# -*- coding: utf-8 -*-
from odoo import fields, models


class AISessionSkillGrant(models.Model):
    _name = 'ai.session.skill.grant'
    _description = 'AI Session Skill Pre-Approval Grant'
    _order = 'id desc'

    session_id = fields.Many2one(
        'ai.agent.session',
        string="Session",
        required=True,
        ondelete='cascade',
        index=True,
    )
    skill_id = fields.Many2one(
        'ai.skill',
        string="Skill",
        required=True,
        ondelete='cascade',
        index=True,
    )
    user_id = fields.Many2one(
        'res.users',
        string="Granted By User",
        required=True,
        ondelete='cascade',
        index=True,
        default=lambda self: self.env.user,
    )

    _sql_constraints = [
        (
            'session_skill_user_unique',
            'unique(session_id, skill_id, user_id)',
            'This skill is already granted for this session and user.',
        ),
    ]
