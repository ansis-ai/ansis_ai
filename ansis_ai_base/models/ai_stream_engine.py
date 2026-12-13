# -*- coding: utf-8 -*-
import json
import logging
import time

from odoo import _
from odoo.exceptions import UserError

from .llm_provider import iter_openai_sse_stream

_logger = logging.getLogger(__name__)


def sse_frame(event_name, payload):
    return f"event: {event_name}\ndata: {json.dumps(payload, default=str)}\n\n"


def parse_sse_frame(raw_frame):
    """Parse an SSE frame formatted by ``sse_frame`` into ``(event_name, payload_dict)``."""
    ev_name = 'message'
    data_lines = []
    for line in (raw_frame or '').splitlines():
        if line.startswith('event:'):
            ev_name = line[6:].strip()
        elif line.startswith('data:'):
            data_lines.append(line[5:].strip())
    data_str = '\n'.join(data_lines).strip()
    try:
        payload = json.loads(data_str) if data_str else {}
    except Exception:
        payload = {'raw': data_str}
    return ev_name, payload


def stream_native_turn_events(
    with_env,
    ctx_data,
    human_uid,
    prompt_text='',
    attachment_ids=None,
    resume_only=False,
    start_ts=None,
):
    """Stream native Gemini / Ollama Cloud / OpenAI-compatible turn using short-lived cursors."""
    start_ts = start_ts or time.time()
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
                                    yield sse_frame('token', {'text': txt})
                            elif d_type == 'thought_summary':
                                content = getattr(delta, 'content', None)
                                txt = getattr(content, 'text', '') if content else ''
                                if txt:
                                    step_thought.append(txt)
                                    yield sse_frame('thought', {'text': txt})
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
                                        yield sse_frame('citation', cit)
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
                                                    yield sse_frame('citation', cit)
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
                    yield sse_frame('error', {'message': _("Gemini streaming failed: %s") % str(exc)})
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
                                yield sse_frame('token', {'text': txt})
                        elif ev_type == 'thought':
                            txt = ev.get('text') or ''
                            if txt:
                                step_thought.append(txt)
                                yield sse_frame('thought', {'text': txt})
                        elif ev_type == 'tool_call' and ev.get('tool_call'):
                            step_tool_calls.append(ev['tool_call'])
                        elif ev_type in ('usage', 'done') and ev.get('usage'):
                            step_usage = ev['usage']
                except Exception as exc:
                    yield sse_frame('error', {'message': _("Provider streaming failed: %s") % str(exc)})
                    return
            else:
                res = stream_holder['res']
                if res.get('content'):
                    step_text.append(res['content'])
                    yield sse_frame('token', {'text': res['content']})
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

                for tc in step_tool_calls:
                    tc_id = tc.get('id') or f"call_{current_step}"
                    fn_name = tc.get('function', {}).get('name', '')
                    fn_args_raw = tc.get('function', {}).get('arguments', '{}')
                    yield sse_frame('tool_start', {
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
                        yield sse_frame('approval_required', {'approval': paused_approval})
                        break

                    yield sse_frame('tool_result', {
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
            yield sse_frame('done', {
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

        if interrupted or paused_approval:
            yield sse_frame('done', {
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
            yield sse_frame('token', {'text': limit_msg})
            yield sse_frame('done', {
                'session_id': ctx_data['session_id'],
                'message_id': msg_id,
                'interrupted': False,
                'paused_for_approval': False,
            })
    except Exception as exc:
        _logger.error("Agent stream turn error: %s", exc, exc_info=True)
        yield sse_frame('error', {'message': str(exc)})


def stream_turn_events(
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
    Generator executing a streaming multi-step agent turn via short-lived DB cursors.

    Shared by ``ansis_ai_workspace`` (Conduit SSE) and ``ansis_ai_discuss`` (Discuss DM/@mention).
    Dispatches through ``ai.workspace.adapter._get_stream_callable(adapter_code)`` so
    both native and Google ADK runtimes share one pipeline.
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
            allow_empty=(provider.provider_type in ('ollama', 'generic_openai', 'hermes')),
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
        yield sse_frame('error', {'message': str(e)})
        return

    yield sse_frame('start', {
        'session_id': ctx_data['session_id'],
        'session_name': ctx_data['session_name'],
        'user_message_id': ctx_data['user_msg_id'],
    })

    adapter_code = ctx_data.get('adapter_code') or 'native'
    stream_fn = with_env(
        lambda env: env['ai.workspace.adapter'].for_code(adapter_code)._get_stream_callable(adapter_code)
    )
    stream_callable = stream_fn or stream_native_turn_events
    yield from stream_callable(
        with_env=with_env,
        ctx_data=ctx_data,
        human_uid=human_uid,
        prompt_text=prompt_text,
        attachment_ids=attachment_ids,
        resume_only=resume_only,
        start_ts=start_ts,
    )
