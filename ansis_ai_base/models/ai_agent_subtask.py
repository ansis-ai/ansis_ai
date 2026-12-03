# -*- coding: utf-8 -*-
import json
import logging
from odoo import models, fields, api, _
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class AIAgentSubtask(models.Model):
    _name = 'ai.agent.subtask'
    _description = 'AI Agent Delegated Subtask'
    _order = 'id desc'

    name = fields.Char(string="Subtask Goal", required=True)
    parent_session_id = fields.Many2one(
        'ai.agent.session',
        string="Parent Session",
        required=True,
        ondelete='cascade',
        index=True
    )
    parent_agent_id = fields.Many2one(
        'res.users',
        string="Parent Agent",
        domain=[('is_ai_agent', '=', True)],
        required=True
    )
    child_agent_id = fields.Many2one(
        'res.users',
        string="Child Specialist Agent",
        domain=[('is_ai_agent', '=', True)],
        required=True
    )
    human_user_id = fields.Many2one(
        'res.users',
        string="Human User Context",
        required=True,
        default=lambda self: self.env.user
    )

    goal = fields.Text(string="Delegated Goal / Instructions", required=True)
    context_data = fields.Text(string="Context & Constraints")
    
    status = fields.Selection([
        ('pending', 'Pending'),
        ('running', 'Running'),
        ('completed', 'Completed'),
        ('failed', 'Failed'),
    ], string="Status", default='pending', required=True, index=True)

    child_session_id = fields.Many2one(
        'ai.agent.session',
        string="Child Execution Session",
        ondelete='set null'
    )
    result_summary = fields.Text(string="Synthesized Result")
    error_message = fields.Text(string="Error Details")

    def execute_subtask(self):
        """
        Executes subagent with isolated context and returns synthesized result.
        """
        self.ensure_one()
        self.status = 'running'
        env = self.env

        # 1. Create fresh isolated child session
        child_session = env['ai.agent.session'].create({
            'name': f"Subtask: {self.name} (Parent #{self.parent_session_id.id})",
            'user_id': self.human_user_id.id,
            'agent_id': self.child_agent_id.id,
            'state': 'active',
        })
        self.child_session_id = child_session.id

        # 2. Prepare subagent initial prompt
        delegated_prompt = f"""# DELEGATED SUBTASK
**Goal**: {self.goal}

**Context & Background**:
{self.context_data or 'None provided.'}

Execute the subtask using your available tools. When complete, provide a concise, factual summary of findings or actions taken."""

        child_session.append_message(
            role='user',
            content=delegated_prompt,
            user_id=self.human_user_id.id
        )

        # 3. Synchronous loop for subtask execution
        provider = self.child_agent_id.agent_provider_id or env['llm.provider'].search([('active', '=', True)], limit=1)
        if not provider:
            self.status = 'failed'
            self.error_message = "No active LLM provider for child agent."
            return {"success": False, "error": self.error_message}

        system_prompt = self.child_agent_id.build_system_prompt(self.human_user_id, session=child_session, query_text=self.goal)
        
        # Tools filtering: Block recursive delegation and clarify tools for subagents
        blocked_codes = {'odoo_delegate_task', 'odoo_clarify', 'odoo_schedule_cron'}
        child_skills = self.child_agent_id.agent_skill_ids.filtered(lambda s: s.active and s.code not in blocked_codes)
        tools = [s.to_openai_tool() for s in child_skills]

        messages = [{"role": "system", "content": system_prompt}] + child_session.get_history()
        max_steps = self.child_agent_id.agent_max_steps or 4
        step = 1
        final_summary = ""

        try:
            while step <= max_steps:
                res = provider.chat_completion(messages=messages, tools=tools if tools else None)
                content = res.get('content') or ""
                tool_calls = res.get('tool_calls') or []

                if tool_calls:
                    messages.append({'role': 'assistant', 'content': content, 'tool_calls': tool_calls})
                    child_session.append_message(role='assistant', content=content, tool_calls=tool_calls, user_id=self.child_agent_id.id)

                    for tc in tool_calls:
                        fn_name = tc.get('function', {}).get('name')
                        fn_args = tc.get('function', {}).get('arguments', '{}')
                        skill = env['ai.skill'].search([('code', '=', fn_name), ('active', '=', True)], limit=1)

                        if not skill:
                            tool_result_str = json.dumps({"error": f"Tool {fn_name} not found"})
                        else:
                            parsed_args = json.loads(fn_args) if isinstance(fn_args, str) else fn_args
                            result_dict = skill.execute(parsed_args, human_user=self.human_user_id, agent_user=self.child_agent_id, session=child_session)
                            tool_result_str = json.dumps(result_dict, default=str)

                        messages.append({'role': 'tool', 'tool_call_id': tc.get('id'), 'content': tool_result_str})
                        child_session.append_message(role='tool', content=tool_result_str, tool_call_id=tc.get('id'), user_id=self.child_agent_id.id)

                    step += 1
                else:
                    final_summary = content
                    child_session.append_message(role='assistant', content=final_summary, user_id=self.child_agent_id.id)
                    break

            if not final_summary:
                final_summary = "Subtask completed."

            self.write({
                'status': 'completed',
                'result_summary': final_summary,
            })
            return {"success": True, "result": final_summary, "child_session_id": child_session.id}

        except Exception as e:
            _logger.error("Subtask delegation execution failed: %s", e, exc_info=True)
            self.write({
                'status': 'failed',
                'error_message': str(e),
            })
            return {"success": False, "error": str(e)}
