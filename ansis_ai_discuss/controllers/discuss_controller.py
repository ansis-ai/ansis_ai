# -*- coding: utf-8 -*-
import logging

from odoo import http, _
from odoo.exceptions import AccessError, UserError
from odoo.http import request

from ..models.ai_discuss_runner import get_or_open_dm_channel, run_discuss_turn_async

_logger = logging.getLogger(__name__)


class AnsisAIDiscussController(http.Controller):

    def _require_agent_user(self):
        if not request.env.user.has_group('ansis_ai_base.group_ai_agent_user'):
            raise AccessError(_("You do not have permission to interact with AI Agents."))

    @http.route('/ansis_ai/discuss/open_dm', type='json', auth='user', methods=['POST'])
    def open_dm(self, agent_id=None, **kwargs):
        """Open or reuse a 1:1 Discuss DM channel with an active AI Virtual Agent."""
        self._require_agent_user()
        Users = request.env['res.users'].sudo()
        agent = Users.browse(int(agent_id)).exists() if agent_id else Users.browse()
        if not agent or not agent.is_ai_agent or not agent.active:
            agent = Users.search([
                ('is_ai_agent', '=', True),
                ('active', '=', True),
            ], order='id asc', limit=1)
        if not agent:
            raise UserError(_("No active AI Virtual Agent is configured."))

        channel, session = get_or_open_dm_channel(request.env, request.env.user, agent)
        return {
            'channel_id': channel.id,
            'session_id': session.id,
            'agent_id': agent.id,
            'agent_name': agent.name,
            'active_id': f'discuss.channel_{channel.id}',
        }

    @http.route('/ansis_ai/discuss/approval/resolve', type='json', auth='user', methods=['POST'])
    def resolve_approval(self, approval_id, decision='once', answer=None, message_id=None, **kwargs):
        """Resolve an inline Needs You approval/clarification card in Discuss and resume."""
        self._require_agent_user()
        adapter = request.env['ai.workspace.adapter']
        approval = request.env['ai.agent.approval'].browse(int(approval_id)).exists()
        if not approval:
            raise UserError(_("Approval request not found."))

        serialized = adapter.resolve_request(approval_id, decision=decision, answer=answer)

        Msg = request.env['mail.message'].sudo()
        linked_msgs = Msg.search([('ai_approval_id', '=', approval.id)])
        if message_id:
            linked_msgs |= Msg.browse(int(message_id)).exists()
        for msg in linked_msgs:
            msg._bus_send_store(msg, {'ai_approval': serialized})

        session = approval.session_id
        if (
            session
            and session.channel_id
            and session.state == 'active'
            and not request.env.context.get('no_discuss_async_spawn')
        ):
            dbname = request.env.cr.dbname
            human_uid = request.env.uid
            channel_id = session.channel_id.id
            session_id = session.id
            agent_uid = session.agent_id.id

            def _resume():
                run_discuss_turn_async(
                    dbname=dbname,
                    uid=human_uid,
                    channel_id=channel_id,
                    session_id=session_id,
                    agent_user_id=agent_uid,
                    prompt_text='',
                    resume_only=True,
                )

            request.env.cr.postcommit.add(_resume)

        return {
            'ok': True,
            'approval': serialized,
            'resumed': bool(session and session.channel_id),
        }
