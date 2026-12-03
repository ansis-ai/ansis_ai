# -*- coding: utf-8 -*-
import json
import logging
from odoo.addons.component.core import Component

_logger = logging.getLogger(__name__)


class AIAgentRestService(Component):
    _inherit = 'base.rest.service'
    _name = 'ai.agent.rest.service'
    _description = 'AI Agent REST Service (OCA base_rest)'
    _usage = 'ai-agent'
    _collection_name = 'ai.agent.services'

    def run(self, **params):
        """
        POST /api/ai-agent/run
        Enqueues an AI agent run job asynchronously.
        """
        agent_id = params.get('agent_id')
        user_message = params.get('message')
        session_id = params.get('session_id')
        channel_id = params.get('channel_id')

        if not agent_id or not user_message:
            return {'success': False, 'error': 'agent_id and message are required.'}

        env = self.env
        agent = env['res.users'].browse(int(agent_id)).exists()
        if not agent or not agent.is_ai_agent:
            return {'success': False, 'error': f"Agent {agent_id} is not an AI Agent."}

        human_user = env.user

        if session_id:
            session = env['ai.agent.session'].browse(int(session_id)).exists()
        else:
            session = env['ai.agent.session'].create({
                'name': f"REST Run: {agent.name} - {human_user.name}",
                'user_id': human_user.id,
                'agent_id': agent.id,
                'channel_id': int(channel_id) if channel_id else False,
                'state': 'active',
            })

        session.append_message(
            role='user',
            content=user_message,
            user_id=human_user.id
        )

        env['ai.agent.processor'].with_delay().process_agent_message_job(
            session_id=session.id,
            channel_id=int(channel_id) if channel_id else False,
            human_user_id=human_user.id,
            agent_user_id=agent.id,
            user_message=user_message
        )

        return {
            'success': True,
            'session_id': session.id,
            'status': 'enqueued',
        }

    def execute_tool(self, **params):
        """
        POST /api/ai-agent/execute_tool
        Directly executes an AI skill in the human user's context.
        """
        tool_name = params.get('tool_name') or params.get('skill_code')
        arguments = params.get('arguments') or {}
        agent_id = params.get('agent_id')
        session_id = params.get('session_id')

        if not tool_name:
            return {'success': False, 'error': 'tool_name is required.'}

        env = self.env
        skill = env['ai.skill'].search([('code', '=', tool_name), ('active', '=', True)], limit=1)
        if not skill:
            return {'success': False, 'error': f"Skill '{tool_name}' not found."}

        agent_user = env['res.users'].browse(int(agent_id)).exists() if agent_id else None
        session = env['ai.agent.session'].browse(int(session_id)).exists() if session_id else None

        result = skill.execute(
            arguments,
            human_user=env.user,
            agent_user=agent_user,
            session=session
        )
        return result
