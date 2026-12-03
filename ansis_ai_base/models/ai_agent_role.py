# -*- coding: utf-8 -*-
from odoo import models, fields, api


class AIAgentRole(models.Model):
    _name = 'ai.agent.role'
    _description = 'AI Agent Role & Archetype'
    _order = 'sequence, name'

    name = fields.Char(string="Role Name", required=True)
    code = fields.Char(string="Role Code", required=True, index=True)
    sequence = fields.Integer(default=10)
    description = fields.Text(string="Description", help="Purpose and operational scope of this agent role.")

    default_soul = fields.Text(
        string="Default SOUL (Markdown)",
        help="Core identity, behavioral guidelines, tone of voice, and ethical constraints (Markdown format).",
        default="""# Identity & Character
You are an intelligent, proactive Virtual AI Assistant inside Odoo ERP.

## Core Behavioral Traits:
- Direct, concise, and structured communication.
- Highly accurate with numbers, dates, and financial metrics.
- Proactively call available Odoo tools to find facts rather than hallucinating.
- Respect permissions and confidentiality at all times.
"""
    )

    default_system_prompt = fields.Text(
        string="Default System Prompt",
        help="Specific operational instructions and guidelines for this role.",
        default="""You have direct access to Odoo tools. 
When asked a question:
1. Identify if information is available in the Odoo database or knowledge base.
2. Call appropriate tools to retrieve necessary data before answering.
3. Formulate a clear, actionable response based strictly on facts found.
"""
    )

    skill_ids = fields.Many2many(
        'ai.skill',
        'ai_agent_role_skill_rel',
        'role_id',
        'skill_id',
        string="Default Skills"
    )

    default_max_steps = fields.Integer(string="Default Max Steps", default=5)
    active = fields.Boolean(default=True)

    _sql_constraints = [
        ('code_unique', 'unique(code)', 'The role code must be unique!'),
    ]
