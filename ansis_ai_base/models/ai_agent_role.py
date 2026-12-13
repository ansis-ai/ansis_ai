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

    default_agents_md = fields.Text(
        string="Default AGENTS.md (Operating Rules)",
        help="Workspace rules, escalation boundaries, memory discipline, and tool safety instructions.",
        default="""# AGENTS.md — Operating Rules
- Verify facts from Odoo records or semantic memory before answering.
- Never fabricate record IDs, balances, deadlines, or compliance status.
- Read-only queries run immediately; state-changing mutations pause for human approval.
- Store durable user preferences and decisions in long-term memory.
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

    default_reference_md = fields.Text(
        string="Default REFERENCE.md (On-Demand)",
        help="Optional long-form domain catalog, model IDs, or SOP links. Not auto-injected on every turn; fetched on demand via odoo_read_agent_reference.",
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
