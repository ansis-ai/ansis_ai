# -*- coding: utf-8 -*-
import base64
import json
import logging
import time
from contextlib import contextmanager

from odoo import api, fields, http, _
from odoo.exceptions import AccessError, UserError
from odoo.http import Response, request
from odoo.modules.registry import Registry
from odoo.addons.ansis_ai_base.models.llm_provider import iter_openai_sse_stream

_logger = logging.getLogger(__name__)

MAX_UPLOAD_BYTES = 25 * 1024 * 1024  # 25 MB


def _sse_frame(event_name, payload):
    return f"event: {event_name}\ndata: {json.dumps(payload, default=str)}\n\n"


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
    """
    Generator executing a streaming multi-step agent turn using short-lived DB cursors.

    ``with_env(fn)`` runs ``fn(env)`` inside a short-lived transaction and commits/closes
    before any external Gemini HTTP streaming begins, preventing PostgreSQL pool exhaustion.
    """
    attachment_ids = [int(a) for a in (attachment_ids or []) if a]
    start_ts = time.time()

    def _init_turn(env):
        session = env['ai.agent.session'].browse(int(session_id)).exists()
        if not session:
            raise UserError(_("Session not found."))
        session.check_access('write')
        human_user = env['res.users'].browse(human_uid).exists()
        agent = session.agent_id
        if not agent or not agent.is_ai_agent:
            raise UserError(_("Session has no active AI Virtual Agent."))

        session.write({'interrupt_requested': False})

        adapter = env['ai.workspace.adapter']
        context_snapshot = None
        if active_res_model and active_res_id:
            session.write({
                'active_res_model': active_res_model,
                'active_res_id': int(active_res_id),
            })
            context_snapshot = adapter.get_record_context(active_res_model, int(active_res_id))
        elif session.active_res_model and session.active_res_id:
            context_snapshot = adapter.get_record_context(session.active_res_model, session.active_res_id)

        if not resume_only:
            if not (prompt_text or '').strip() and not attachment_ids:
                raise UserError(_("Message text or an attachment is required."))
            meta = {'viewing': context_snapshot} if context_snapshot else {}
            user_msg = session.append_message(
                role='user',
                content=(prompt_text or '').strip(),
                user_id=human_user.id,
                attachment_ids=attachment_ids,
                metadata=meta,
            )
            # Auto-title new chats from first user message
            if session.name.startswith('Chat with ') or session.name == 'New AI Session':
                snippet = ((prompt_text or '').strip() or 'Attachment')[:48]
                if snippet:
                    session.write({'name': snippet})
        else:
            user_msg = False

        provider = agent.agent_provider_id
        if not provider:
            provider = env['llm.provider'].sudo().search([
                ('active', '=', True),
                '|', ('company_id', '=', human_user.company_id.id), ('company_id', '=', False),
            ], order='company_id desc, sequence asc', limit=1)
        if not provider:
            raise UserError(_("No active LLM Provider is configured."))

        api_key = provider.resolve_api_key(
            user=human_user,
            allow_empty=(provider.provider_type == 'ollama'),
        )
        system_prompt = agent.build_system_prompt(human_user, session=session, query_text=prompt_text)
        if context_snapshot:
            system_prompt += (
                "\n\n---\n\n## CURRENT ODOO RECORD CONTEXT (Viewing)\n"
                f"- Model: `{context_snapshot['res_model']}` (`{context_snapshot['model_label']}`)\n"
                f"- Record ID: `{context_snapshot['res_id']}`\n"
                f"- Display Name: **{context_snapshot['display_name']}**\n"
                f"- Snapshot Fields: `{json.dumps(context_snapshot.get('fields', {}), default=str)}`"
            )

        tools = agent.get_openai_tools()
        history = session.get_history(limit=24)

        adapter_code = session.adapter_code or adapter._get_agent_adapter_code(agent)
        return {
            'session_id': session.id,
            'session_name': session.name,
            'user_msg_id': user_msg.id if user_msg else False,
            'agent_id': agent.id,
            'agent_name': agent.name,
            'adapter_code': adapter_code,
            'max_steps': agent.agent_max_steps or 6,
            'provider_id': provider.id,
            'provider_type': provider.provider_type,
            'provider_api_base': provider.api_base or '',
            'provider_chat_model': provider.chat_model or '',
            'provider_headers_json': provider.headers_json or '',
            'provider_temperature': provider.temperature,
            'provider_max_tokens': provider.max_tokens,
            'api_key': api_key,
            'model_override': session.model_override or '',
            'enable_web_search': bool(session.enable_web_search),
            'previous_interaction_id': session.external_session_ref or '',
            'system_prompt': system_prompt,
            'tools': tools,
            'history': history,
            'company_id': human_user.company_id.id,
            'attachment_ids': attachment_ids,
            'active_res_model': session.active_res_model or '',
            'active_res_id': session.active_res_id or 0,
        }

    try:
        ctx_data = with_env(_init_turn)
    except Exception as e:
        yield _sse_frame('error', {'message': str(e)})
        return

    yield _sse_frame('start', {
        'session_id': ctx_data['session_id'],
        'session_name': ctx_data['session_name'],
        'user_message_id': ctx_data['user_msg_id'],
    })

    adapter_code = ctx_data.get('adapter_code') or 'native'
    if adapter_code != 'native':
        stream_fn = with_env(
            lambda env: env['ai.workspace.adapter'].for_code(adapter_code)._get_stream_callable(adapter_code)
        )
        if stream_fn:
            yield from stream_fn(
                with_env=with_env,
                ctx_data=ctx_data,
                human_uid=human_uid,
                prompt_text=prompt_text,
                attachment_ids=attachment_ids,
                resume_only=resume_only,
                start_ts=start_ts,
            )
            return

    messages = [{'role': 'system', 'content': ctx_data['system_prompt']}] + ctx_data['history']
    max_steps = ctx_data['max_steps']
    current_step = 1
    prev_inter_id = ctx_data['previous_interaction_id']
    total_in = 0
    total_out = 0
    total_thought = 0
    interrupted = False
    paused_approval = None
    last_interrupt_check = [0.0]

    def _should_stop():
        now_t = time.time()
        if now_t - last_interrupt_check[0] < 0.35:
            return False
        last_interrupt_check[0] = now_t

        def _check(env):
            rec = env['ai.agent.session'].browse(ctx_data['session_id']).exists()
            return bool(rec and rec.interrupt_requested)

        return with_env(_check)

    try:
        while current_step <= max_steps:
            if _should_stop():
                interrupted = True
                break

            step_text = []
            step_thought = []
            step_citations = []
            step_tool_calls = []
            step_usage = {}
            step_inter_id = prev_inter_id

            stream_holder = {}

            def _prepare_provider_stream(env):
                provider = env['llm.provider'].sudo().browse(ctx_data['provider_id'])
                human_user = env['res.users'].browse(human_uid)
                atts = (
                    env['ir.attachment'].browse(ctx_data['attachment_ids']).exists()
                    if (current_step == 1 and ctx_data['attachment_ids'] and not resume_only)
                    else None
                )
                if provider.provider_type == 'gemini':
                    client = provider._get_genai_client(ctx_data['api_key'])
                    req_kwargs = provider._build_gemini_request_kwargs(
                        messages=messages,
                        tools=ctx_data['tools'] or None,
                        attachments=atts,
                        client=client,
                        model_override=ctx_data['model_override'] or None,
                        enable_web_search=ctx_data['enable_web_search'],
                        previous_interaction_id=prev_inter_id or None,
                        stream=True,
                    )
                    stream_holder['mode'] = 'gemini'
                    stream_holder['client'] = client
                    stream_holder['req_kwargs'] = req_kwargs
                    stream_holder['model_name'] = req_kwargs.get('model') or provider.chat_model or 'gemini-4-hydrogen'
                elif provider.provider_type in ('hermes', 'openai', 'ollama', 'generic_openai'):
                    req_cfg = provider._prepare_openai_stream_request(
                        messages=messages,
                        tools=ctx_data['tools'] or None,
                        api_key=ctx_data['api_key'],
                        human_user=human_user,
                        model_override=ctx_data['model_override'] or None,
                    )
                    stream_holder['mode'] = 'openai_stream'
                    stream_holder['req_cfg'] = req_cfg
                    stream_holder['model_name'] = req_cfg['payload'].get('model') or provider.chat_model or 'default'
                else:
                    # Non-streaming fallback executes inside short-lived cursor cleanly
                    res = provider.chat_completion(messages=messages, tools=ctx_data['tools'] or None)
                    stream_holder['mode'] = 'sync_result'
                    stream_holder['res'] = res
                    stream_holder['model_name'] = provider.chat_model or 'default'

            with_env(_prepare_provider_stream)

            if stream_holder['mode'] == 'gemini':
                client = stream_holder['client']
                req_kwargs = stream_holder['req_kwargs']
                seen_urls = set()
                pending_fc = {}
                try:
                    for event in client.interactions.create(**req_kwargs):
                        if _should_stop():
                            interrupted = True
                            break
                        ev_type = getattr(event, 'event_type', None)
                        if ev_type == 'interaction.created':
                            inter = getattr(event, 'interaction', None)
                            if inter and getattr(inter, 'id', None):
                                step_inter_id = inter.id
                        elif ev_type == 'step.start':
                            idx = getattr(event, 'index', 0)
                            step = getattr(event, 'step', None)
                            if step and getattr(step, 'type', None) == 'function_call':
                                pending_fc[idx] = {
                                    'id': getattr(step, 'id', None) or f"call_{current_step}_{idx}",
                                    'name': getattr(step, 'name', '') or '',
                                    'arguments': getattr(step, 'arguments', None),
                                    'arg_chunks': [],
                                }
                        elif ev_type == 'step.delta':
                            idx = getattr(event, 'index', 0)
                            delta = getattr(event, 'delta', None)
                            if not delta:
                                continue
                            d_type = getattr(delta, 'type', None)
                            if d_type == 'text':
                                txt = getattr(delta, 'text', '') or ''
                                if txt:
                                    step_text.append(txt)
                                    yield _sse_frame('token', {'text': txt})
                            elif d_type == 'thought_summary':
                                content = getattr(delta, 'content', None)
                                txt = getattr(content, 'text', '') if content else ''
                                if txt:
                                    step_thought.append(txt)
                                    yield _sse_frame('thought', {'text': txt})
                            elif d_type == 'arguments_delta':
                                arg_piece = getattr(delta, 'arguments', '') or ''
                                if idx in pending_fc and arg_piece:
                                    pending_fc[idx]['arg_chunks'].append(arg_piece)
                            elif d_type == 'text_annotation_delta':
                                for ann in getattr(delta, 'annotations', None) or []:
                                    url = getattr(ann, 'url', None)
                                    title = getattr(ann, 'title', None) or url
                                    if url and url not in seen_urls:
                                        seen_urls.add(url)
                                        cit = {'title': title, 'url': url}
                                        step_citations.append(cit)
                                        yield _sse_frame('citation', cit)
                        elif ev_type == 'step.stop':
                            idx = getattr(event, 'index', 0)
                            fc = pending_fc.pop(idx, None)
                            if fc:
                                args_str = (
                                    ''.join(fc['arg_chunks'])
                                    if fc['arg_chunks']
                                    else json.dumps(fc.get('arguments') or {})
                                )
                                step_tool_calls.append({
                                    'id': fc['id'],
                                    'type': 'function',
                                    'function': {'name': fc['name'], 'arguments': args_str},
                                })
                        elif ev_type == 'interaction.completed':
                            inter = getattr(event, 'interaction', None)
                            if inter:
                                step_inter_id = getattr(inter, 'id', None) or step_inter_id
                                u = getattr(inter, 'usage', None)
                                if u:
                                    step_usage = {
                                        'prompt_tokens': int(getattr(u, 'total_input_tokens', 0) or 0),
                                        'completion_tokens': int(getattr(u, 'total_output_tokens', 0) or 0),
                                        'thought_tokens': int(getattr(u, 'total_thought_tokens', 0) or 0),
                                        'total_tokens': int(getattr(u, 'total_tokens', 0) or 0),
                                    }
                                seen_fc_ids = {tc['id'] for tc in step_tool_calls}
                                for s_idx, step in enumerate(getattr(inter, 'steps', None) or []):
                                    s_type = getattr(step, 'type', None)
                                    if s_type == 'function_call':
                                        fc_id = getattr(step, 'id', None) or f"call_{current_step}_{s_idx}"
                                        if fc_id not in seen_fc_ids:
                                            seen_fc_ids.add(fc_id)
                                            step_tool_calls.append({
                                                'id': fc_id,
                                                'type': 'function',
                                                'function': {
                                                    'name': getattr(step, 'name', '') or '',
                                                    'arguments': json.dumps(getattr(step, 'arguments', None) or {}),
                                                },
                                            })
                                    elif s_type == 'model_output':
                                        for blk in getattr(step, 'content', None) or []:
                                            for ann in getattr(blk, 'annotations', None) or []:
                                                url = getattr(ann, 'url', None)
                                                title = getattr(ann, 'title', None) or url
                                                if url and url not in seen_urls:
                                                    seen_urls.add(url)
                                                    cit = {'title': title, 'url': url}
                                                    step_citations.append(cit)
                                                    yield _sse_frame('citation', cit)
                    if not interrupted:
                        for idx, fc in list(pending_fc.items()):
                            args_str = (
                                ''.join(fc['arg_chunks'])
                                if fc['arg_chunks']
                                else json.dumps(fc.get('arguments') or {})
                            )
                            step_tool_calls.append({
                                'id': fc['id'],
                                'type': 'function',
                                'function': {'name': fc['name'], 'arguments': args_str},
                            })
                except Exception as exc:
                    yield _sse_frame('error', {'message': _("Gemini streaming failed: %s") % str(exc)})
                    return
            elif stream_holder['mode'] == 'openai_stream':
                try:
                    for ev in iter_openai_sse_stream(stream_holder['req_cfg'], should_stop=_should_stop):
                        if _should_stop():
                            interrupted = True
                            break
                        ev_type = ev.get('type')
                        if ev_type == 'token':
                            txt = ev.get('text') or ''
                            if txt:
                                step_text.append(txt)
                                yield _sse_frame('token', {'text': txt})
                        elif ev_type == 'thought':
                            txt = ev.get('text') or ''
                            if txt:
                                step_thought.append(txt)
                                yield _sse_frame('thought', {'text': txt})
                        elif ev_type == 'tool_call' and ev.get('tool_call'):
                            step_tool_calls.append(ev['tool_call'])
                        elif ev_type in ('usage', 'done') and ev.get('usage'):
                            step_usage = ev['usage']
                except Exception as exc:
                    yield _sse_frame('error', {'message': _("Provider streaming failed: %s") % str(exc)})
                    return
            else:
                res = stream_holder['res']
                if res.get('content'):
                    step_text.append(res['content'])
                    yield _sse_frame('token', {'text': res['content']})
                step_tool_calls.extend(res.get('tool_calls') or [])
                step_usage = res.get('usage') or {}

            prev_inter_id = step_inter_id or prev_inter_id
            total_in += int(step_usage.get('prompt_tokens', 0) or 0)
            total_out += int(step_usage.get('completion_tokens', 0) or 0)
            total_thought += int(step_usage.get('thought_tokens', 0) or 0)

            assistant_text = ''.join(step_text)
            thought_text = ''.join(step_thought)

            if interrupted:
                if assistant_text or thought_text:
                    def _save_partial(env):
                        session = env['ai.agent.session'].browse(ctx_data['session_id'])
                        session.append_message(
                            role='assistant',
                            content=assistant_text,
                            thinking_content=thought_text,
                            citations=step_citations,
                            metadata={'interrupted': True, 'model': stream_holder['model_name']},
                            user_id=ctx_data['agent_id'],
                        )
                        session.write({'interrupt_requested': False})

                    with_env(_save_partial)
                break

            if step_tool_calls:
                # Persist assistant tool-call message
                def _save_tc_assistant(env):
                    session = env['ai.agent.session'].browse(ctx_data['session_id'])
                    session.append_message(
                        role='assistant',
                        content=assistant_text,
                        tool_calls=step_tool_calls,
                        thinking_content=thought_text,
                        citations=step_citations,
                        metadata={'model': stream_holder['model_name']},
                        user_id=ctx_data['agent_id'],
                    )
                    if prev_inter_id:
                        session.write({'external_session_ref': prev_inter_id})

                with_env(_save_tc_assistant)
                messages.append({
                    'role': 'assistant',
                    'content': assistant_text,
                    'tool_calls': step_tool_calls,
                })

                # Execute each tool call inside short-lived cursors
                for tc in step_tool_calls:
                    tc_id = tc.get('id') or f"call_{current_step}"
                    fn_name = tc.get('function', {}).get('name', '')
                    fn_args_raw = tc.get('function', {}).get('arguments', '{}')
                    yield _sse_frame('tool_start', {
                        'tool_call_id': tc_id,
                        'name': fn_name,
                        'arguments': fn_args_raw,
                    })

                    def _exec_skill(env):
                        session = env['ai.agent.session'].browse(ctx_data['session_id'])
                        human_user = env['res.users'].browse(human_uid)
                        agent = env['res.users'].browse(ctx_data['agent_id'])
                        skill = env['ai.skill'].search([('code', '=', fn_name), ('active', '=', True)], limit=1)
                        if not skill:
                            res_dict = {'success': False, 'error': f"Tool '{fn_name}' not found."}
                        else:
                            try:
                                parsed_args = json.loads(fn_args_raw) if isinstance(fn_args_raw, str) else (fn_args_raw or {})
                            except Exception:
                                parsed_args = {}
                            res_dict = skill.with_context(current_tool_call_id=tc_id).execute(
                                parsed_args,
                                human_user=human_user,
                                agent_user=agent,
                                session=session,
                            )

                        res_str = json.dumps(res_dict, default=str)
                        if res_dict.get('approval_required') and res_dict.get('approval_id'):
                            approval_id = int(res_dict['approval_id'])
                            approval = env['ai.agent.approval'].browse(approval_id).exists()
                            # Link an inline approval message in the session transcript
                            session.append_message(
                                role='assistant',
                                content='',
                                user_id=agent.id,
                                approval_id=approval_id,
                                metadata={'kind': 'needs_you', 'tool_call_id': tc_id},
                            )
                            serialized_app = env['ai.workspace.adapter']._serialize_approval(approval) if approval else None
                            return {'paused': True, 'approval': serialized_app, 'result': res_dict}

                        session.append_message(
                            role='tool',
                            content=res_str,
                            tool_call_id=tc_id,
                            user_id=agent.id,
                        )
                        return {'paused': False, 'result': res_dict, 'result_str': res_str}

                    exec_out = with_env(_exec_skill)
                    if exec_out.get('paused'):
                        paused_approval = exec_out.get('approval')
                        yield _sse_frame('approval_required', {'approval': paused_approval})
                        break

                    yield _sse_frame('tool_result', {
                        'tool_call_id': tc_id,
                        'name': fn_name,
                        'result': exec_out['result'],
                    })
                    messages.append({
                        'role': 'tool',
                        'tool_call_id': tc_id,
                        'content': exec_out['result_str'],
                    })

                if paused_approval:
                    break
                current_step += 1
                continue

            # Final assistant answer (no tool calls)
            def _save_final(env):
                session = env['ai.agent.session'].browse(ctx_data['session_id'])
                duration_ms = int((time.time() - start_ts) * 1000)
                msg = session.append_message(
                    role='assistant',
                    content=assistant_text,
                    thinking_content=thought_text,
                    citations=step_citations,
                    metadata={'model': stream_holder['model_name']},
                    user_id=ctx_data['agent_id'],
                )
                msg.write({
                    'duration_ms': duration_ms,
                    'model_name': stream_holder['model_name'],
                })
                updates = {'interrupt_requested': False}
                if prev_inter_id:
                    updates['external_session_ref'] = prev_inter_id
                session.write(updates)

                cost_usd = 0.0
                if 'ai.usage.log' in env and (total_in or total_out or total_thought):
                    usage_rec = env['ai.usage.log'].record_usage(
                        user_id=human_uid,
                        model_name=stream_holder['model_name'],
                        input_tokens=total_in,
                        output_tokens=total_out,
                        thought_tokens=total_thought,
                        total_tokens=total_in + total_out + total_thought,
                        session_id=session.id,
                        message_id=msg.id,
                        agent_id=ctx_data['agent_id'],
                        provider_id=ctx_data['provider_id'],
                        provider_type=ctx_data['provider_type'],
                        company_id=ctx_data['company_id'],
                        res_model=ctx_data.get('active_res_model') or False,
                        res_id=ctx_data.get('active_res_id') or False,
                        duration_ms=duration_ms,
                    )
                    cost_usd = float(usage_rec.estimated_cost_usd or 0.0)
                return {
                    'message_id': msg.id,
                    'cost_usd': round(cost_usd, 6),
                    'duration_ms': duration_ms,
                    'model_name': stream_holder['model_name'],
                }

            save_meta = with_env(_save_final)
            yield _sse_frame('done', {
                'session_id': ctx_data['session_id'],
                'message_id': save_meta['message_id'],
                'interrupted': False,
                'paused_for_approval': False,
                'model_name': save_meta['model_name'],
                'duration_ms': save_meta['duration_ms'],
                'cost_usd': save_meta['cost_usd'],
                'usage': {
                    'input_tokens': total_in,
                    'output_tokens': total_out,
                    'thought_tokens': total_thought,
                    'total_tokens': total_in + total_out + total_thought,
                    'cost_usd': save_meta['cost_usd'],
                },
            })
            return

        # Reached max_steps or interrupted or paused_for_approval
        if interrupted or paused_approval:
            yield _sse_frame('done', {
                'session_id': ctx_data['session_id'],
                'interrupted': interrupted,
                'paused_for_approval': bool(paused_approval),
                'approval': paused_approval,
            })
        else:
            limit_msg = _("I reached the maximum number of reasoning steps (%s) before finishing.") % max_steps
            def _save_limit(env):
                session = env['ai.agent.session'].browse(ctx_data['session_id'])
                return session.append_message(role='assistant', content=limit_msg, user_id=ctx_data['agent_id']).id

            msg_id = with_env(_save_limit)
            yield _sse_frame('token', {'text': limit_msg})
            yield _sse_frame('done', {
                'session_id': ctx_data['session_id'],
                'message_id': msg_id,
                'interrupted': False,
                'paused_for_approval': False,
            })
    except Exception as exc:
        _logger.error("Workspace stream turn error: %s", exc, exc_info=True)
        yield _sse_frame('error', {'message': str(exc)})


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
                _sse_frame('error', {'message': 'session_id is required'}),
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
