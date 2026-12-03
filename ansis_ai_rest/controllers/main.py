# -*- coding: utf-8 -*-
import json
import logging
from odoo import http, _
from odoo.http import request, Response

_logger = logging.getLogger(__name__)

# Register OCA base_rest OpenAPI Controller
try:
    from odoo.addons.base_rest.controllers import main as base_rest_main

    class AIAgentBaseRestController(base_rest_main.RestController):
        """
        OCA base_rest entrypoint exposing OpenAPI / Swagger documentation
        and routing to registered RestService components (ai-agent, ai-knowledge).
        Root: /api/v1/ai-agent/... and /api/v1/ai-knowledge/...
        """
        _root_path = '/api/v1/'
        _collection_name = 'ai.agent.services'
        _default_auth = 'user'

except ImportError:
    _logger.warning("OCA base_rest controller could not be imported.")
    base_rest_main = None


class AIAgentRestController(http.Controller):
    """
    Native JSON HTTP endpoints providing direct REST access for external clients,
    webhooks, and Hermes agents.
    """

    def _json_response(self, data, status=200):
        return Response(
            json.dumps(data, default=str),
            status=status,
            headers={'Content-Type': 'application/json'}
        )

    def _error_response(self, error_msg, status=400):
        return self._json_response({'success': False, 'error': error_msg}, status=status)

    @http.route('/api/agent/run', type='json', auth='user', methods=['POST'], csrf=False)
    def api_agent_run(self, **kwargs):
        """
        Trigger an AI Agent run from external client or webhook.
        Payload:
        {
          "agent_id": 5,
          "message": "Find all overdue invoices and summarize them.",
          "session_id": 12,
          "channel_id": null
        }
        """
        data = request.get_json_data() or kwargs
        agent_id = data.get('agent_id')
        user_message = data.get('message')
        session_id = data.get('session_id')
        channel_id = data.get('channel_id')

        if not agent_id or not user_message:
            return {'success': False, 'error': 'agent_id and message are required.'}

        env = request.env
        agent = env['res.users'].browse(int(agent_id)).exists()
        if not agent or not agent.is_ai_agent:
            return {'success': False, 'error': f"Agent ID {agent_id} is not a valid AI Virtual Agent."}

        human_user = env.user

        if session_id:
            session = env['ai.agent.session'].browse(int(session_id)).exists()
        else:
            session = env['ai.agent.session'].create({
                'name': f"API Session: {agent.name} - {human_user.name}",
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
            'message': 'AI Agent execution job has been enqueued asynchronously.',
        }

    @http.route('/api/agent/session/<int:session_id>/history', type='http', auth='user', methods=['GET'], csrf=False)
    def api_agent_session_history(self, session_id, **kwargs):
        """Retrieve conversation messages for a session."""
        session = request.env['ai.agent.session'].browse(session_id).exists()
        if not session:
            return self._error_response("Session not found.", status=404)

        if session.user_id.id != request.env.uid and not request.env.user.has_group('ansis_ai_base.group_ai_agent_manager'):
            return self._error_response("Access Denied.", status=403)

        limit = int(request.params.get('limit', 50))
        messages = request.env['ai.agent.message'].search([
            ('session_id', '=', session.id)
        ], order='id asc', limit=limit)

        data = [
            {
                'id': m.id,
                'role': m.role,
                'content': m.content,
                'tool_call_id': m.tool_call_id,
                'tool_calls': json.loads(m.tool_calls_json) if m.tool_calls_json else None,
                'create_date': m.create_date,
            }
            for m in messages
        ]
        return self._json_response({'success': True, 'session_id': session.id, 'messages': data})

    @http.route('/api/agent/tool/execute', type='json', auth='user', methods=['POST'], csrf=False)
    def api_agent_tool_execute(self, **kwargs):
        """
        Execute an Odoo AI skill/tool directly.
        Payload:
        {
          "tool_name": "odoo_search_read",
          "arguments": {"model": "res.partner", "domain": [["is_company", "=", true]]},
          "agent_id": 5,
          "session_id": 12
        }
        """
        data = request.get_json_data() or kwargs
        tool_name = data.get('tool_name') or data.get('skill_code')
        arguments = data.get('arguments') or {}
        agent_id = data.get('agent_id')
        session_id = data.get('session_id')

        if not tool_name:
            return {'success': False, 'error': 'tool_name is required.'}

        env = request.env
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

    @http.route('/api/knowledge/search', type='json', auth='user', methods=['POST'], csrf=False)
    def api_knowledge_search(self, **kwargs):
        """
        Semantic vector search endpoint.
        Payload:
        {
          "query": "return policy for electronics",
          "collection_ids": [1, 2],
          "limit": 5,
          "threshold": 0.3
        }
        """
        data = request.get_json_data() or kwargs
        query = data.get('query')
        collection_ids = data.get('collection_ids')
        limit = int(data.get('limit', 5))
        threshold = float(data.get('threshold', 0.3))

        if not query:
            return {'success': False, 'error': 'query is required.'}

        if 'ai.knowledge.chunk' not in request.env:
            return {'success': False, 'error': 'Knowledge base module (ansis_ai_knowledge) is not installed.'}

        results = request.env['ai.knowledge.chunk'].similarity_search(
            query_text=query,
            collection_ids=collection_ids,
            limit=limit,
            threshold=threshold
        )
        return {'success': True, 'count': len(results), 'results': results}

    @http.route('/api/agent/message', type='json', auth='user', methods=['POST'], csrf=False)
    def api_agent_message_append(self, **kwargs):
        """Append a message to a session."""
        data = request.get_json_data() or kwargs
        session_id = data.get('session_id')
        role = data.get('role', 'user')
        content = data.get('content', '')

        if not session_id or not content:
            return {'success': False, 'error': 'session_id and content are required.'}

        session = request.env['ai.agent.session'].browse(int(session_id)).exists()
        if not session:
            return {'success': False, 'error': 'Session not found.'}

        msg = session.append_message(role=role, content=content, user_id=request.env.uid)
        return {'success': True, 'message_id': msg.id}

    @http.route('/api/agent/run/log', type='json', auth='user', methods=['POST'], csrf=False)
    def api_agent_run_log(self, **kwargs):
        """Log execution telemetry for external run."""
        data = request.get_json_data() or kwargs
        session_id = data.get('session_id')
        agent_id = data.get('agent_id')
        steps = data.get('steps', 1)
        total_tokens = data.get('total_tokens', 0)
        duration = data.get('duration', 0.0)

        run = request.env['ai.agent.run'].create({
            'session_id': int(session_id) if session_id else False,
            'agent_id': int(agent_id) if agent_id else False,
            'human_user_id': request.env.uid,
            'status': 'completed',
            'steps': steps,
            'total_tokens': total_tokens,
            'duration': duration,
        })
        return {'success': True, 'run_id': run.id}

    @http.route('/api/agent/memory/extract', type='json', auth='user', methods=['POST'], csrf=False)
    def api_agent_memory_extract(self, **kwargs):
        """Trigger memory extraction."""
        data = request.get_json_data() or kwargs
        session_id = data.get('session_id')
        agent_id = data.get('agent_id')

        if not session_id:
            return {'success': False, 'error': 'session_id is required.'}

        request.env['ai.agent.processor'].with_delay().extract_memories_job(
            session_id=int(session_id),
            human_user_id=request.env.uid,
            agent_user_id=int(agent_id) if agent_id else False
        )
        return {'success': True, 'message': 'Memory extraction enqueued.'}
