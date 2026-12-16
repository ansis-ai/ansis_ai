# -*- coding: utf-8 -*-
import base64
import json
import logging
from contextlib import contextmanager

from odoo import api, fields, http, _
from odoo.exceptions import AccessError, UserError
from odoo.http import Response, request
from odoo.modules.registry import Registry
from odoo.addons.ansis_ai_base.models.ai_stream_engine import sse_frame, stream_turn_events

_logger = logging.getLogger(__name__)

MAX_UPLOAD_BYTES = 25 * 1024 * 1024  # 25 MB


def _stream_turn_events(
    with_env,
    session_id,
    human_uid,
    prompt_text='',
    attachment_ids=None,
    active_res_model='',
    active_res_id=0,
    resume_only=False,
):
    """Delegate turn streaming to the shared cursor-safe engine in ansis_ai_base."""
    yield from stream_turn_events(
        with_env=with_env,
        session_id=session_id,
        human_uid=human_uid,
        prompt_text=prompt_text,
        attachment_ids=attachment_ids,
        active_res_model=active_res_model,
        active_res_id=active_res_id,
        resume_only=resume_only,
    )


class AnsisAIWorkspaceController(http.Controller):

    def _require_workspace_user(self):
        if not request.env.user.has_group('ansis_ai_base.group_ai_agent_user'):
            raise AccessError(_("You do not have permission to use AI Workspace."))

    def _validate_http_csrf(self, token):
        if not token or not request.validate_csrf(token):
            raise AccessError(_("Invalid or missing CSRF token."))

    def _get_byok_status(self, user, provider_type='gemini'):
        supported_providers = ('gemini', 'ollama', 'openai', 'anthropic')
        active_ptype = provider_type if provider_type in supported_providers else 'gemini'
        providers_map = {}

        for ptype in supported_providers:
            has_user_key = False
            key_masked = ''
            last_test_status = 'untested'
            last_tested_at = ''
            if 'ai.user.api.key' in request.env:
                rec = request.env['ai.user.api.key'].search([
                    ('user_id', '=', user.id),
                    ('provider_type', '=', ptype),
                    ('active', '=', True),
                ], limit=1)
                if rec:
                    has_user_key = True
                    key_masked = rec.key_masked or ''
                    last_test_status = rec.last_test_status or 'untested'
                    last_tested_at = fields.Datetime.to_string(rec.last_tested_at) if rec.last_tested_at else ''

            has_fallback = False
            provider = request.env['llm.provider'].sudo().search([
                ('provider_type', '=', ptype),
                ('active', '=', True),
                '|', ('company_id', '=', user.company_id.id), ('company_id', '=', False),
            ], order='company_id desc, sequence asc', limit=1)
            if provider:
                is_local_ollama = ptype == 'ollama' and (
                    'localhost' in (provider.api_base or '') or '127.0.0.1' in (provider.api_base or '')
                )
                if is_local_ollama or (
                    getattr(provider, 'allow_company_fallback', True)
                    and (getattr(provider, 'encrypted_api_key', False) or provider.api_key)
                ):
                    has_fallback = True

            providers_map[ptype] = {
                'provider_type': ptype,
                'has_user_key': has_user_key,
                'key_masked': key_masked,
                'last_test_status': last_test_status,
                'last_tested_at': last_tested_at,
                'has_company_fallback': has_fallback,
                'ready': has_user_key or has_fallback,
            }

        selected = dict(providers_map[active_ptype])
        selected['providers'] = providers_map
        return selected

    @http.route('/ansis_ai/workspace/bootstrap', type='json', auth='user')
    def bootstrap(self, include_archived=False, search_text=''):
        self._require_workspace_user()
        adapter = request.env['ai.workspace.adapter']
        user = request.env.user
        models_catalog = []
        if hasattr(request.env['llm.provider'], 'get_gemini_model_catalog'):
            models_catalog = request.env['llm.provider'].get_gemini_model_catalog()
        return {
            'user': {
                'id': user.id,
                'name': user.name,
                'partner_id': user.partner_id.id,
                'company_id': user.company_id.id,
                'company_name': user.company_id.name,
            },
            'bots': adapter.list_bots(user=user),
            'sessions': adapter.list_sessions(user=user, include_archived=include_archived, search_text=search_text),
            'pending_approvals': adapter.list_pending_requests(user=user),
            'byok': self._get_byok_status(user),
            'models': models_catalog,
        }

    @http.route('/ansis_ai/workspace/session/create', type='json', auth='user')
    def session_create(self, agent_id=None, title=None, context_record=None):
        self._require_workspace_user()
        return request.env['ai.workspace.adapter'].create_session(
            user=request.env.user,
            agent_id=agent_id,
            title=title,
            context_record=context_record,
        )

    @http.route('/ansis_ai/workspace/session/update', type='json', auth='user')
    def session_update(self, session_id, **vals):
        self._require_workspace_user()
        session = request.env['ai.agent.session'].browse(int(session_id)).exists()
        if not session:
            raise UserError(_("Session not found."))
        session.check_access('write')
        allowed = {'name', 'pinned', 'archived', 'model_override', 'enable_web_search', 'state'}
        safe_vals = {k: v for k, v in vals.items() if k in allowed}
        if safe_vals:
            session.write(safe_vals)
        return request.env['ai.workspace.adapter']._serialize_session(session)

    @http.route('/ansis_ai/workspace/session/messages', type='json', auth='user')
    def session_messages(self, session_id, limit=200):
        self._require_workspace_user()
        return {
            'session_id': int(session_id),
            'messages': request.env['ai.workspace.adapter'].get_messages(session_id, limit=limit),
        }

    @http.route('/ansis_ai/workspace/stream', type='http', auth='user', methods=['POST'], csrf=False)
    def stream_turn(self, **kwargs):
        self._require_workspace_user()
        raw_body = request.httprequest.get_data(as_text=True) or '{}'
        try:
            payload = json.loads(raw_body)
        except Exception:
            payload = dict(kwargs)

        csrf_tok = request.httprequest.headers.get('X-CSRF-Token') or payload.get('csrf_token')
        self._validate_http_csrf(csrf_tok)

        session_id = payload.get('session_id')
        if not session_id:
            return Response(
                sse_frame('error', {'message': 'session_id is required'}),
                status=400,
                mimetype='text/event-stream',
            )

        db_name = request.env.cr.dbname
        uid = request.env.uid
        ctx = dict(request.env.context)

        def _with_short_cursor(fn):
            registry = Registry(db_name)
            with registry.cursor() as cr:
                env = api.Environment(cr, uid, ctx)
                result = fn(env)
                cr.commit()
                return result

        gen = _stream_turn_events(
            with_env=_with_short_cursor,
            session_id=int(session_id),
            human_uid=uid,
            prompt_text=payload.get('message', ''),
            attachment_ids=payload.get('attachment_ids') or [],
            active_res_model=payload.get('active_res_model') or '',
            active_res_id=int(payload.get('active_res_id') or 0),
            resume_only=bool(payload.get('resume_only')),
        )
        return Response(
            gen,
            direct_passthrough=True,
            mimetype='text/event-stream',
            headers={
                'Cache-Control': 'no-cache, no-transform',
                'X-Accel-Buffering': 'no',
            },
        )

    @http.route('/ansis_ai/workspace/interrupt', type='json', auth='user')
    def interrupt(self, session_id):
        self._require_workspace_user()
        return request.env['ai.workspace.adapter'].interrupt_turn(session_id)

    @http.route('/ansis_ai/workspace/approval/<int:approval_id>', type='json', auth='user')
    def resolve_approval(self, approval_id, decision='once', answer=None):
        self._require_workspace_user()
        resolved = request.env['ai.workspace.adapter'].resolve_request(
            approval_id=approval_id,
            decision=decision,
            answer=answer,
        )
        return {
            'approval': resolved,
            'pending_approvals': request.env['ai.workspace.adapter'].list_pending_requests(user=request.env.user),
        }

    @http.route('/ansis_ai/workspace/upload', type='http', auth='user', methods=['POST'], csrf=False)
    def upload_attachment(self, **kwargs):
        self._require_workspace_user()
        csrf_tok = request.httprequest.headers.get('X-CSRF-Token') or kwargs.get('csrf_token')
        self._validate_http_csrf(csrf_tok)

        session_id = kwargs.get('session_id')
        if not session_id:
            return request.make_json_response({'error': 'session_id is required'}, status=400)
        session = request.env['ai.agent.session'].browse(int(session_id)).exists()
        if not session:
            return request.make_json_response({'error': 'Session not found'}, status=404)
        session.check_access('write')

        uploaded = request.httprequest.files.get('file')
        if not uploaded:
            return request.make_json_response({'error': 'No file uploaded'}, status=400)
        raw_bytes = uploaded.read()
        if len(raw_bytes) > MAX_UPLOAD_BYTES:
            return request.make_json_response({'error': 'File exceeds 25 MB limit'}, status=413)

        att = request.env['ir.attachment'].create({
            'name': uploaded.filename or 'attachment',
            'datas': base64.b64encode(raw_bytes).decode('ascii'),
            'mimetype': uploaded.mimetype or 'application/octet-stream',
            'res_model': 'ai.agent.session',
            'res_id': session.id,
        })
        return request.make_json_response({
            'id': att.id,
            'name': att.name,
            'mimetype': att.mimetype,
            'file_size': att.file_size,
            'is_image': (att.mimetype or '').startswith('image/'),
            'url': f'/web/content/{att.id}?download=true',
        })

    @http.route('/ansis_ai/workspace/byok', type='json', auth='user')
    def manage_byok(self, action='status', api_key='', label=None, provider_type='gemini'):
        self._require_workspace_user()
        if 'ai.user.api.key' not in request.env:
            raise UserError(_("ansis_ai_base addon is not installed."))
        user = request.env.user
        key_model = request.env['ai.user.api.key']
        ptype = provider_type or 'gemini'

        if action == 'save':
            key_model.set_user_key(raw_key=api_key, user=user, provider_type=ptype, label=label)
        elif action == 'test':
            rec = key_model.search([
                ('user_id', '=', user.id),
                ('provider_type', '=', ptype),
                ('active', '=', True),
            ], limit=1)
            if not rec:
                raise UserError(_("Save a personal %s API key first.") % ptype.upper())
            rec.action_test_key()
        elif action == 'clear':
            key_model.clear_user_key(user=user, provider_type=ptype)

        return self._get_byok_status(user, provider_type=ptype)

    @http.route('/ansis_ai/workspace/bot/persona', type='json', auth='user')
    def bot_persona(self, agent_id, save=False, soul_md=None, agents_md=None, reference_md=None):
        self._require_workspace_user()
        agent = request.env['res.users'].sudo().browse(int(agent_id)).exists()
        if not agent or not agent.is_ai_agent:
            raise UserError(_("AI Virtual Agent not found."))
        can_edit = request.env.user.has_group('ansis_ai_base.group_ai_agent_manager')
        if save:
            if not can_edit:
                raise AccessError(_("Only AI Agent Managers can edit SOUL.md, AGENTS.md, or REFERENCE.md."))
            vals = {}
            if soul_md is not None:
                vals['agent_soul'] = soul_md
            if agents_md is not None:
                vals['agent_agents_md'] = agents_md
            if reference_md is not None:
                vals['agent_reference_md'] = reference_md
            if vals:
                agent.write(vals)
        skills = [
            {
                'id': s.id,
                'name': s.name,
                'code': s.code,
                'skill_type': s.skill_type,
                'category': s.category,
                'description': s.description or '',
                'approval_required': bool(s.approval_required),
            }
            for s in agent.agent_skill_ids.filtered('active')
        ]
        return {
            'agent_id': agent.id,
            'agent_name': agent.name,
            'identity': {
                'name': agent.name,
                'role': agent.agent_role_id.name if agent.agent_role_id else '',
                'company': agent.company_id.name if agent.company_id else '',
            },
            'soul_md': agent.agent_soul or '',
            'agents_md': agent.agent_agents_md or '',
            'reference_md': agent.agent_reference_md or '',
            'skills': skills,
            'can_edit': can_edit,
        }

    @http.route('/ansis_ai/workspace/user/profile', type='json', auth='user')
    def user_profile(self, save=False, user_markdown=None, preferred_language=None):
        self._require_workspace_user()
        user = request.env.user
        profile = request.env['ai.user.profile'].get_or_create_profile(user)
        if save:
            vals = {}
            if user_markdown is not None:
                vals['user_markdown'] = user_markdown
            if preferred_language is not None:
                vals['preferred_language'] = preferred_language
            if vals:
                profile.write(vals)
        return {
            'user_id': user.id,
            'user_name': user.name,
            'preferred_language': profile.preferred_language or '',
            'user_markdown': profile.user_markdown or '',
        }

    @http.route('/ansis_ai/workspace/record_context', type='json', auth='user')
    def record_context(self, res_model, res_id):
        self._require_workspace_user()
        return {
            'record': request.env['ai.workspace.adapter'].get_record_context(res_model, res_id),
        }
