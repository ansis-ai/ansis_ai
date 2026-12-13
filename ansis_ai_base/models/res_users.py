# -*- coding: utf-8 -*-
import json
import logging
from odoo import models, fields, api, _

_logger = logging.getLogger(__name__)


class ResUsers(models.Model):
    _inherit = 'res.users'

    is_ai_agent = fields.Boolean(
        string="Is AI Virtual Agent",
        default=False,
        help="Check this box to designate this user as an autonomous AI Virtual Agent in Odoo."
    )
    agent_soul = fields.Text(
        string="SOUL.md (Agent Personality & Identity)",
        help="Markdown formatted definition of the agent's identity, core personality, communication style, and ethical guardrails."
    )
    agent_agents_md = fields.Text(
        string="AGENTS.md (Operating Rules & Guardrails)",
        help="Markdown operating rules, tool boundaries, escalation gates, and memory discipline injected into the prompt."
    )
    agent_system_prompt = fields.Text(
        string="Agent System Prompt",
        help="Specific system instructions, guidelines, and task handling procedures."
    )
    agent_reference_md = fields.Text(
        string="REFERENCE.md (On-Demand Catalog)",
        help="Optional long-form reference catalog or SOP links. Never auto-injected on every turn; read on demand via odoo_read_agent_reference."
    )
    agent_skill_ids = fields.Many2many(
        'ai.skill',
        'res_users_ai_skill_rel',
        'user_id',
        'skill_id',
        string="Assigned Skills / Tools",
        help="The tools and skills this AI agent is authorized to call."
    )
    agent_max_steps = fields.Integer(
        string="Max Execution Steps",
        default=5,
        help="Maximum number of reasoning / tool execution iterations before returning a response."
    )
    agent_provider_id = fields.Many2one(
        'llm.provider',
        string="LLM Provider Override",
        ondelete='set null',
        help="Specific LLM provider configuration for this agent. If left blank, the system default provider is used."
    )
    agent_role_id = fields.Many2one(
        'ai.agent.role',
        string="Agent Role Archetype",
        ondelete='set null',
        help="Optional role template used to seed skills and prompts."
    )
    hermes_endpoint = fields.Char(
        string="Hermes Gateway URL Override",
        help="Optional custom endpoint URL for external Hermes agent gateway."
    )
    hermes_api_key = fields.Char(
        string="Hermes API Key Override",
        help="Optional API key for external Hermes agent gateway."
    )

    @api.onchange('agent_role_id')
    def _onchange_agent_role_id(self):
        if self.agent_role_id:
            if not self.agent_soul and self.agent_role_id.default_soul:
                self.agent_soul = self.agent_role_id.default_soul
            if not self.agent_agents_md and self.agent_role_id.default_agents_md:
                self.agent_agents_md = self.agent_role_id.default_agents_md
            if not self.agent_system_prompt and self.agent_role_id.default_system_prompt:
                self.agent_system_prompt = self.agent_role_id.default_system_prompt
            if not self.agent_reference_md and self.agent_role_id.default_reference_md:
                self.agent_reference_md = self.agent_role_id.default_reference_md
            if self.agent_role_id.skill_ids:
                self.agent_skill_ids = [(6, 0, self.agent_role_id.skill_ids.ids)]
            if self.agent_role_id.default_max_steps:
                self.agent_max_steps = self.agent_role_id.default_max_steps

    def get_openai_tools(self):
        """
        Convert all assigned skills into OpenAI tool specifications.
        """
        self.ensure_one()
        tools = []
        for skill in self.agent_skill_ids.filtered(lambda s: s.active):
            tools.append(skill.to_openai_tool())
        return tools

    def build_system_prompt(self, human_user, session=None, query_text=""):
        """
        Compile full system prompt context:
        1. Agent SOUL.md & Identity
        2. Agent System Prompt / Role instructions
        3. Human User Profile (USER.md)
        4. Long-Term Facts & Memories
        5. Active Session Todos (Hermes Planning)
        """
        self.ensure_one()
        sections = []

        # 1. Auto-derived Identity Header (from res.users) + SOUL.md
        identity_parts = [f"- **Agent Name**: {self.name}"]
        if self.agent_role_id:
            identity_parts.append(f"- **Role**: {self.agent_role_id.name}")
        if self.company_id:
            identity_parts.append(f"- **Company**: {self.company_id.name}")
        soul = self.agent_soul or """# Agent Identity
You are an intelligent AI Virtual User in Odoo ERP.
Be helpful, accurate, and concise. Use tools to find real data before answering."""
        sections.append(
            "## 1. IDENTITY & SOUL (SOUL.md)\n"
            + "\n".join(identity_parts)
            + f"\n\n{soul.strip()}"
        )

        # 2. AGENTS.md Operating Rules (+ 1-line on-demand REFERENCE.md pointer if present)
        agents_blocks = []
        if self.agent_agents_md:
            agents_blocks.append(self.agent_agents_md.strip())
        has_reference = bool(
            (self.agent_reference_md or '').strip()
            or (self.agent_role_id and (self.agent_role_id.default_reference_md or '').strip())
        )
        if has_reference:
            agents_blocks.append(
                "An on-demand `REFERENCE.md` catalog is attached to this agent — call "
                "`odoo_read_agent_reference` only when you need detailed reference tables or SOPs."
            )
        if agents_blocks:
            sections.append("## 2. OPERATING RULES (AGENTS.md)\n" + "\n\n".join(agents_blocks))

        # 3. System Instructions
        if self.agent_system_prompt:
            sections.append(f"## 3. OPERATIONAL INSTRUCTIONS\n{self.agent_system_prompt.strip()}")

        # 4. User Profile (USER.md)
        if human_user:
            profile = self.env['ai.user.profile'].get_or_create_profile(human_user)
            user_context = profile.to_prompt_context()
            if user_context:
                sections.append(f"## 4. USER CONTEXT (USER.md)\n{user_context}")

        # 5. Long-Term Memories (Pinned + pgvector Semantic Recall)
        if human_user:
            memories = self.env['ai.agent.memory'].recall_for_prompt(
                human_user,
                query_text=query_text or "",
                top_pinned=5,
                semantic_limit=5,
                provider=self.agent_provider_id,
            )
            if memories:
                memory_lines = [
                    f"- [{m.memory_type or 'fact'}] **{m.key}**: {m.value}"
                    for m in memories
                ]
                sections.append("## 5. USER MEMORIES & SEMANTIC RECALL\n" + "\n".join(memory_lines))

        # 6. Active Session Todos (Hermes Planning)
        if session and session.todo_ids:
            todo_block = session.format_todos_for_injection()
            if todo_block:
                sections.append(f"## 6. ACTIVE TASK PLAN\n{todo_block}")

        return "\n\n---\n\n".join(sections)

    def get_agent_reference_md(self, query=''):
        """Return optional on-demand REFERENCE.md catalog without auto-injecting every turn."""
        self.ensure_one()
        agent = self.sudo()
        if not agent.is_ai_agent:
            return {'has_reference': False, 'reference_md': ''}
        text = (
            agent.agent_reference_md
            or (agent.agent_role_id.default_reference_md if agent.agent_role_id else '')
            or ''
        ).strip()
        if not text:
            return {'has_reference': False, 'reference_md': ''}
        q = (query or '').strip().lower()
        if q:
            tokens = [t for t in q.split() if len(t) >= 2]
            sections = text.split('\n## ')
            matched = []
            for idx, sec in enumerate(sections):
                blk = sec if idx == 0 else '## ' + sec
                low = blk.lower()
                if any(tok in low for tok in tokens):
                    matched.append(blk)
            if matched:
                text = '\n\n'.join(matched)
        return {
            'has_reference': True,
            'agent_name': agent.name,
            'reference_md': text[:24000],
        }
