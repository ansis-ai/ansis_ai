# -*- coding: utf-8 -*-
import json
import logging
from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError
from .ai_stream_engine import stream_native_turn_events

_logger = logging.getLogger(__name__)


class AIWorkspaceAdapter(models.AbstractModel):
    """
    Pluggable transport/backend adapter boundary for the AI Workspace UI.

    Default ``adapter_code = 'native'`` executes against ``ansis_ai_base``
    records and configured ``llm.provider`` backends (such as ``ansis_ai_gemini``).
    Future phases (e.g., Phase 4 external ``hermes serve`` bridge) can subclass
    and register additional adapter codes via ``_get_adapter_handlers()``.
    """

    _name = 'ai.workspace.adapter'
    _description = 'AI Workspace Pluggable Backend Adapter'

    @api.model
    def _get_adapter_handlers(self):
        return {'native': self}

    @api.model
    def for_code(self, adapter_code='native'):
        handlers = self._get_adapter_handlers()
        return handlers.get(adapter_code or 'native', self)

    @api.model
    def _get_agent_adapter_code(self, agent):
        return 'native'

    @api.model
    def _get_stream_callable(self, adapter_code='native'):
        if (adapter_code or 'native') == 'native':
            return stream_native_turn_events
        return None

    @api.model
    def list_bots(self, user=None):
        """Return available AI Virtual Agents visible to the user."""
        agents = self.env['res.users'].sudo().search([
            ('is_ai_agent', '=', True),
            ('active', '=', True),
        ], order='id asc')
        bots = []
        for agent in agents:
            provider = agent.agent_provider_id or self.env['llm.provider'].sudo().search([
                ('active', '=', True),
                '|', ('company_id', '=', False), ('company_id', '=', (user or self.env.user).company_id.id),
            ], order='company_id desc, sequence asc', limit=1)
            bots.append({
                'id': agent.id,
                'name': agent.name,
                'login': agent.login,
                'role': agent.agent_role_id.name if agent.agent_role_id else _('AI Assistant'),
                'role_code': agent.agent_role_id.code if agent.agent_role_id else '',
                'description': agent.agent_role_id.description if agent.agent_role_id else '',
                'provider_type': provider.provider_type if provider else '',
                'default_model': provider.chat_model if provider else '',
                'skill_count': len(agent.agent_skill_ids.filtered(lambda s: s.active)),
                'adapter_code': self._get_agent_adapter_code(agent),
                'avatar_url': f'/web/image/res.partner/{agent.partner_id.id}/avatar_128' if agent.partner_id else '',
            })
        return bots

    @api.model
    def _serialize_session(self, session):
        last_msg = self.env['ai.agent.message'].search([
            ('session_id', '=', session.id),
            ('role', 'in', ('user', 'assistant')),
        ], order='id desc', limit=1)
        pending_count = self.env['ai.agent.approval'].search_count([
            ('session_id', '=', session.id),
            ('status', '=', 'pending'),
        ])
        return {
            'id': session.id,
            'name': session.name,
            'agent_id': session.agent_id.id,
            'agent_name': session.agent_id.name,
            'state': session.state,
            'pinned': bool(session.pinned),
            'archived': bool(session.archived),
            'adapter_code': session.adapter_code or 'native',
            'model_override': session.model_override or '',
            'enable_web_search': bool(session.enable_web_search),
            'active_res_model': session.active_res_model or '',
            'active_res_id': session.active_res_id or 0,
            'message_count': session.message_count,
            'total_tokens_used': session.total_tokens_used,
            'total_cost_usd': round(session.total_cost_usd or 0.0, 6),
            'pending_approvals': pending_count,
            'preview': (last_msg.content or '')[:120] if last_msg else '',
            'last_activity': fields.Datetime.to_string(session.last_activity) if session.last_activity else '',
        }

    @api.model
    def list_sessions(self, user=None, include_archived=False, search_text=''):
        target_user = user or self.env.user
        domain = [('user_id', '=', target_user.id)]
        if not include_archived:
            domain.append(('archived', '=', False))
        if search_text:
            domain.append(('name', 'ilike', search_text))
        sessions = self.env['ai.agent.session'].search(
            domain,
            order='pinned desc, last_activity desc, id desc',
            limit=100,
        )
        return [self._serialize_session(s) for s in sessions]

    @api.model
    def create_session(self, user=None, agent_id=None, title=None, context_record=None):
        target_user = user or self.env.user
        if agent_id:
            agent = self.env['res.users'].sudo().browse(int(agent_id)).exists()
            if not agent or not agent.is_ai_agent:
                raise UserError(_("Selected AI agent does not exist."))
        else:
            agent = self.env['res.users'].sudo().search([
                ('is_ai_agent', '=', True),
                ('active', '=', True),
            ], order='id asc', limit=1)
            if not agent:
                raise UserError(_("No active AI Virtual Agent is configured yet."))

        vals = {
            'name': (title or _("Chat with %s") % agent.name)[:120],
            'user_id': target_user.id,
            'agent_id': agent.id,
            'company_id': target_user.company_id.id,
            'adapter_code': self._get_agent_adapter_code(agent),
            'state': 'active',
        }
        if context_record and context_record.get('res_model') and context_record.get('res_id'):
            vals['active_res_model'] = context_record['res_model']
            vals['active_res_id'] = int(context_record['res_id'])
        session = self.env['ai.agent.session'].create(vals)
        return self._serialize_session(session)

    @api.model
    def get_messages(self, session_id, limit=200):
        session = self.env['ai.agent.session'].browse(int(session_id)).exists()
        if not session:
            raise UserError(_("Session not found."))
        session.check_access('read')

        msgs = self.env['ai.agent.message'].search(
            [('session_id', '=', session.id)],
            order='id asc',
            limit=limit,
        )
        out = []
        for m in msgs:
            citations = []
            if m.citations_json:
                try:
                    citations = json.loads(m.citations_json)
                except Exception:
                    citations = []
            tool_calls = []
            if m.tool_calls_json:
                try:
                    tool_calls = json.loads(m.tool_calls_json)
                except Exception:
                    tool_calls = []
            metadata = {}
            if m.metadata_json:
                try:
                    metadata = json.loads(m.metadata_json)
                except Exception:
                    metadata = {}
            approval_data = None
            if m.approval_id:
                approval_data = self._serialize_approval(m.approval_id)
            out.append({
                'id': m.id,
                'role': m.role,
                'content': m.content or '',
                'thinking': m.thinking_content or '',
                'tool_call_id': m.tool_call_id or '',
                'tool_calls': tool_calls,
                'citations': citations,
                'metadata': metadata,
                'approval': approval_data,
                'attachments': [
                    {
                        'id': att.id,
                        'name': att.name,
                        'mimetype': att.mimetype or 'application/octet-stream',
                        'file_size': att.file_size,
                        'is_image': (att.mimetype or '').startswith('image/'),
                        'url': f'/web/content/{att.id}?download=true',
                    }
                    for att in m.attachment_ids
                ],
                'token_count': m.token_count,
                'input_tokens': m.input_tokens,
                'output_tokens': m.output_tokens,
                'thought_tokens': m.thought_tokens,
                'estimated_cost_usd': round(m.estimated_cost_usd or 0.0, 6),
                'duration_ms': m.duration_ms,
                'model_name': m.model_name or '',
                'create_date': fields.Datetime.to_string(m.create_date) if m.create_date else '',
            })
        return out

    @api.model
    def _serialize_approval(self, approval):
        options = []
        if approval.question_options_json:
            try:
                options = json.loads(approval.question_options_json)
            except Exception:
                options = []
        args = {}
        if approval.arguments_json:
            try:
                args = json.loads(approval.arguments_json)
            except Exception:
                args = {'raw': approval.arguments_json}
        return {
            'id': approval.id,
            'session_id': approval.session_id.id if approval.session_id else False,
            'session_name': approval.session_id.name if approval.session_id else '',
            'agent_id': approval.agent_id.id,
            'agent_name': approval.agent_id.name,
            'skill_id': approval.skill_id.id if approval.skill_id else False,
            'skill_name': approval.skill_id.name if approval.skill_id else '',
            'skill_code': approval.skill_id.code if approval.skill_id else '',
            'request_type': approval.request_type,
            'status': approval.status,
            'decision_scope': approval.decision_scope or '',
            'reason': approval.reason or '',
            'arguments': args,
            'options': options,
            'user_answer': approval.user_answer or '',
            'action_result': approval.action_result or '',
            'tool_call_id': approval.tool_call_id or '',
            'create_date': fields.Datetime.to_string(approval.create_date) if approval.create_date else '',
        }

    @api.model
    def list_pending_requests(self, user=None):
        target_user = user or self.env.user
        approvals = self.env['ai.agent.approval'].search([
            ('user_id', '=', target_user.id),
            ('status', '=', 'pending'),
        ], order='id desc', limit=50)
        return [self._serialize_approval(a) for a in approvals]

    @api.model
    def resolve_request(self, approval_id, decision='once', answer=None):
        approval = self.env['ai.agent.approval'].browse(int(approval_id)).exists()
        if not approval:
            raise UserError(_("Approval request not found."))
        approval.check_access('write')
        if decision == 'deny':
            approval.action_reject()
        else:
            scope = 'session' if decision == 'session' else 'once'
            approval.action_approve_with_scope(scope=scope, answer=answer)
        return self._serialize_approval(approval)

    @api.model
    def interrupt_turn(self, session_id):
        session = self.env['ai.agent.session'].browse(int(session_id)).exists()
        if not session:
            return {'ok': False}
        session.check_access('write')
        session.write({'interrupt_requested': True})
        return {'ok': True, 'session_id': session.id}

    @api.model
    def get_record_context(self, res_model, res_id):
        """Fetch ACL-checked metadata and key fields for the active Odoo record chip."""
        if not res_model or not res_id or res_model not in self.env:
            return None
        try:
            rec = self.env[res_model].browse(int(res_id)).exists()
            if not rec:
                return None
            rec.check_access('read')
            model_rec = self.env['ir.model'].sudo().search([('model', '=', res_model)], limit=1)
            candidate_fields = [
                'name', 'display_name', 'state', 'stage_id', 'partner_id',
                'user_id', 'amount_total', 'currency_id', 'date_order',
                'invoice_date_due', 'email', 'phone',
            ]
            summary_fields = {}
            for fname in candidate_fields:
                if fname in rec._fields and fname not in ('id',):
                    try:
                        val = rec[fname]
                        if isinstance(val, models.BaseModel):
                            summary_fields[fname] = val.display_name
                        elif val not in (False, None, ''):
                            summary_fields[fname] = val
                    except AccessError:
                        continue
            return {
                'res_model': res_model,
                'res_id': rec.id,
                'model_label': model_rec.name if model_rec else res_model,
                'display_name': rec.display_name or f"{res_model}#{rec.id}",
                'fields': summary_fields,
            }
        except AccessError:
            return None
