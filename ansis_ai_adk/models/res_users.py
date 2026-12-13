# -*- coding: utf-8 -*-
from odoo import fields, models


class ResUsers(models.Model):
    _inherit = 'res.users'

    agent_runtime = fields.Selection([
        ('native', 'Native Odoo Streamer'),
        ('adk', 'Google ADK (Multi-Model / Multi-Agent)'),
    ], string="Agent Runtime Engine", default='native', required=True,
       help="Select 'Google ADK' to execute turns with Google ADK (supports multi-agent Sequential/Parallel/Loop workflows and LiteLLM model routing).")

    adk_workflow_mode = fields.Selection([
        ('single', 'Single LlmAgent (or Transfer Team)'),
        ('sequential', 'SequentialAgent Pipeline'),
        ('parallel', 'ParallelAgent Fan-Out'),
        ('loop', 'LoopAgent Iterative'),
    ], string="ADK Workflow Mode", default='single', required=True)

    adk_sub_agent_ids = fields.Many2many(
        'res.users',
        'res_users_adk_sub_agent_rel',
        'parent_agent_id',
        'sub_agent_id',
        domain=[('is_ai_agent', '=', True)],
        string="ADK Sub-Agents",
        help="Optional specialist AI Virtual Agents composed into Sequential, Parallel, Loop, or sub-agent delegation flows.",
    )
    adk_max_loop_iterations = fields.Integer(
        string="ADK Max Loop Iterations",
        default=3,
        help="Maximum iterations when ADK Workflow Mode is set to LoopAgent Iterative.",
    )
    adk_enable_memory_tool = fields.Boolean(
        string="Enable ADK pgvector Memory Tool",
        default=True,
        help="Expose an on-demand odoo_memory_search tool backed by OdooPgVectorMemoryService.",
    )
