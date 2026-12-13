# -*- coding: utf-8 -*-
import asyncio
import json
import logging
import re
import time
import uuid

from google.adk.agents import LlmAgent, LoopAgent, ParallelAgent, SequentialAgent
from google.adk.agents.run_config import RunConfig, StreamingMode
from google.adk.runners import Runner
from google.genai import types
from odoo import _

from .adk_model_factory import build_adk_model, strip_litellm_prefix
from .adk_services import OdooMemorySearchTool, OdooPgVectorMemoryService, OdooSessionService, OdooSkillTool

_logger = logging.getLogger(__name__)


def _sse_frame(event_name, payload):
    return f"event: {event_name}\ndata: {json.dumps(payload, default=str)}\n\n"


def _sanitize_adk_name(raw_name, uid=None):
    cleaned = re.sub(r'[^a-zA-Z0-9_]', '_', (raw_name or 'agent').strip()).strip('_')
    if not cleaned or not (cleaned[0].isalpha() or cleaned[0] == '_'):
        cleaned = f"agent_{cleaned}" if cleaned else 'agent'
    if uid is not None:
        return f"{cleaned}_{int(uid)}"
    return cleaned


def _resolve_provider_for_agent(env, agent, human_user):
    provider = agent.agent_provider_id
    if not provider:
        provider = env['llm.provider'].sudo().search([
            ('active', '=', True),
            '|', ('company_id', '=', human_user.company_id.id), ('company_id', '=', False),
        ], order='company_id desc, sequence asc', limit=1)
    return provider


def _load_agent_tree_spec(
    env,
    agent,
    human_user,
    session,
    prompt_text='',
    viewing_block='',
    model_override='',
    visited=None,
):
    """Extract pure-Python agent configuration tree inside a short-lived ORM cursor."""
    visited = set(visited or ())
    visited.add(agent.id)

    provider = _resolve_provider_for_agent(env, agent, human_user)
    provider_type = provider.provider_type if provider else 'gemini'
    chat_model = (provider.chat_model if provider else '') or 'gemini-4-hydrogen'
    api_base = (provider.api_base if provider else '') or ''
    headers_json = (provider.headers_json if provider else '') or ''
    api_key = ''
    if provider:
        api_key = provider.resolve_api_key(
            user=human_user,
            allow_empty=(provider_type in ('ollama', 'generic_openai', 'hermes')),
        )

    instruction = agent.build_system_prompt(human_user, session=session, query_text=prompt_text)
    if viewing_block:
        instruction += viewing_block

    skills = [
        {
            'id': s.id,
            'code': s.code,
            'name': s.name,
            'description': s.description or s.name,
            'input_schema': s.input_schema or '',
            'approval_required': bool(s.approval_required),
            'skill_type': s.skill_type,
        }
        for s in agent.agent_skill_ids.filtered(lambda sk: sk.active)
    ]

    effective_override = (model_override or '').strip()
    sub_specs = []
    for sub in agent.adk_sub_agent_ids.filtered(lambda u: u.active and u.is_ai_agent):
        if sub.id in visited:
            continue
        sub_specs.append(
            _load_agent_tree_spec(
                env,
                sub,
                human_user,
                session,
                prompt_text=prompt_text,
                viewing_block=viewing_block,
                model_override='',
                visited=visited,
            )
        )

    return {
        'agent_id': agent.id,
        'agent_name': agent.name,
        'adk_name': _sanitize_adk_name(agent.name, agent.id),
        'description': (agent.agent_role_id.description if agent.agent_role_id else '') or agent.name,
        'workflow_mode': agent.adk_workflow_mode or 'single',
        'max_loop_iterations': max(int(agent.adk_max_loop_iterations or 3), 1),
        'enable_memory_tool': bool(agent.adk_enable_memory_tool),
        'instruction': instruction,
        'provider_id': provider.id if provider else False,
        'provider_type': provider_type,
        'chat_model': effective_override or chat_model,
        'model_override': effective_override,
        'api_base': api_base,
        'headers_json': headers_json,
        'api_key': api_key,
        'skills': skills,
        'sub_agents': sub_specs,
    }


def _make_before_tool_callback(turn_state, with_env, human_uid, session_id):
    def _before_tool(tool, args, tool_context):
        tc_id = getattr(tool_context, 'function_call_id', None) or f"adk_call_{uuid.uuid4().hex[:10]}"
        args_dict = args if isinstance(args, dict) else {}
        turn_state['pending_sse'].append((
            'tool_start',
            {
                'tool_call_id': tc_id,
                'name': tool.name,
                'arguments': json.dumps(args_dict, default=str),
            },
        ))

        if isinstance(tool, OdooSkillTool) and tool.approval_required:
            def _check_and_request_approval(env):
                has_grant = bool(env['ai.session.skill.grant'].sudo().search_count([
                    ('session_id', '=', int(session_id)),
                    ('skill_id', '=', tool.skill_id),
                    ('user_id', '=', int(human_uid)),
                ]))
                if has_grant:
                    return None
                session = env['ai.agent.session'].browse(int(session_id))
                human_user = env['res.users'].browse(int(human_uid))
                agent_user = env['res.users'].browse(tool.agent_uid)
                skill = env['ai.skill'].browse(tool.skill_id).exists()
                if not skill:
                    return None
                res_dict = skill.with_context(current_tool_call_id=tc_id).execute(
                    args_dict,
                    human_user=human_user,
                    agent_user=agent_user,
                    session=session,
                )
                if res_dict.get('approval_required') and res_dict.get('approval_id'):
                    approval_id = int(res_dict['approval_id'])
                    approval = env['ai.agent.approval'].browse(approval_id).exists()
                    session.append_message(
                        role='assistant',
                        content='',
                        user_id=agent_user.id,
                        approval_id=approval_id,
                        metadata={'kind': 'needs_you', 'tool_call_id': tc_id, 'runtime': 'adk'},
                    )
                    serialized_app = env['ai.workspace.adapter']._serialize_approval(approval) if approval else None
                    return {'paused': True, 'approval': serialized_app, 'result': res_dict}
                return None

            gate_res = with_env(_check_and_request_approval)
            if gate_res and gate_res.get('paused'):
                turn_state['paused_approval'] = gate_res.get('approval')
                return gate_res['result']
        return None

    return _before_tool


def _make_after_model_callback(turn_state, agent_spec):
    def _after_model(callback_context, llm_response):
        # ADK invokes after_model_callback on partial chunks too during SSE streaming.
        # Record telemetry once per consolidated (non-partial) LLM response.
        if getattr(llm_response, 'partial', False) is True:
            return None

        um = getattr(llm_response, 'usage_metadata', None)
        if not um:
            return None
        in_tok = int(getattr(um, 'prompt_token_count', 0) or 0)
        cached_tok = int(getattr(um, 'cached_content_token_count', 0) or 0)
        out_tok = int(getattr(um, 'candidates_token_count', 0) or 0)
        th_tok = int(getattr(um, 'thoughts_token_count', 0) or 0)
        tot_tok = int(getattr(um, 'total_token_count', 0) or (in_tok + out_tok + th_tok))
        if not (in_tok or out_tok or th_tok or tot_tok):
            return None

        model_label = strip_litellm_prefix(
            getattr(llm_response, 'model_version', None) or agent_spec['chat_model']
        )
        turn_state['total_in'] += in_tok
        turn_state['total_cached'] += cached_tok
        turn_state['total_out'] += out_tok
        turn_state['total_thought'] += th_tok
        turn_state['usage_calls'].append({
            'agent_id': agent_spec['agent_id'],
            'provider_id': agent_spec['provider_id'],
            'provider_type': agent_spec['provider_type'],
            'model_name': model_label or agent_spec['chat_model'],
            'input_tokens': in_tok,
            'cached_input_tokens': cached_tok,
            'output_tokens': out_tok,
            'thought_tokens': th_tok,
            'total_tokens': tot_tok,
        })
        return None

    return _after_model


def _build_llm_agent_from_spec(
    spec,
    *,
    with_env,
    session_id,
    human_uid,
    memory_service,
    app_name,
    turn_state,
    model_builder=None,
    attach_sub_agents=None,
):
    factory = model_builder or build_adk_model
    adk_model = factory(
        provider_type=spec['provider_type'],
        chat_model=spec['chat_model'],
        api_key=spec['api_key'],
        api_base=spec['api_base'],
        headers_json=spec['headers_json'],
        model_override=spec['model_override'],
    )
    tools = [
        OdooSkillTool(
            skill_id=sk['id'],
            code=sk['code'],
            name_label=sk['name'],
            description=sk['description'],
            input_schema=sk['input_schema'],
            approval_required=sk['approval_required'],
            skill_type=sk['skill_type'],
            with_env=with_env,
            session_id=session_id,
            human_uid=human_uid,
            agent_uid=spec['agent_id'],
            turn_state=turn_state,
        )
        for sk in spec['skills']
    ]
    if spec.get('enable_memory_tool') and memory_service is not None:
        tools.append(
            OdooMemorySearchTool(
                memory_service=memory_service,
                app_name=app_name,
                user_id=str(human_uid),
                turn_state=turn_state,
            )
        )

    kwargs = {
        'name': spec['adk_name'],
        'model': adk_model,
        'description': spec['description'],
        'instruction': spec['instruction'],
        'tools': tools,
        'before_tool_callback': _make_before_tool_callback(turn_state, with_env, human_uid, session_id),
        'after_model_callback': _make_after_model_callback(turn_state, spec),
    }
    if attach_sub_agents:
        kwargs['sub_agents'] = attach_sub_agents
    return LlmAgent(**kwargs)


def _build_root_adk_agent(
    root_spec,
    *,
    with_env,
    session_id,
    human_uid,
    memory_service,
    app_name,
    turn_state,
    model_builder=None,
):
    mode = root_spec.get('workflow_mode') or 'single'
    sub_specs = root_spec.get('sub_agents') or []

    def _build_node(spec):
        children = [_build_node(c) for c in spec.get('sub_agents') or []]
        c_mode = spec.get('workflow_mode') or 'single'
        if not children or c_mode == 'single':
            return _build_llm_agent_from_spec(
                spec,
                with_env=with_env,
                session_id=session_id,
                human_uid=human_uid,
                memory_service=memory_service,
                app_name=app_name,
                turn_state=turn_state,
                model_builder=model_builder,
                attach_sub_agents=children or None,
            )
        if c_mode == 'sequential':
            return SequentialAgent(
                name=f"{spec['adk_name']}_seq",
                description=spec['description'],
                sub_agents=children,
            )
        if c_mode == 'parallel':
            return ParallelAgent(
                name=f"{spec['adk_name']}_par",
                description=spec['description'],
                sub_agents=children,
            )
        if c_mode == 'loop':
            return LoopAgent(
                name=f"{spec['adk_name']}_loop",
                description=spec['description'],
                sub_agents=children,
                max_iterations=spec.get('max_loop_iterations') or 3,
            )
        return _build_llm_agent_from_spec(
            spec,
            with_env=with_env,
            session_id=session_id,
            human_uid=human_uid,
            memory_service=memory_service,
            app_name=app_name,
            turn_state=turn_state,
            model_builder=model_builder,
            attach_sub_agents=children,
        )

    if mode == 'sequential' and sub_specs:
        return SequentialAgent(
            name=f"{root_spec['adk_name']}_seq",
            description=root_spec['description'],
            sub_agents=[_build_node(c) for c in sub_specs],
        )
    if mode == 'parallel' and sub_specs:
        return ParallelAgent(
            name=f"{root_spec['adk_name']}_par",
            description=root_spec['description'],
            sub_agents=[_build_node(c) for c in sub_specs],
        )
    if mode == 'loop' and sub_specs:
        return LoopAgent(
            name=f"{root_spec['adk_name']}_loop",
            description=root_spec['description'],
            sub_agents=[_build_node(c) for c in sub_specs],
            max_iterations=root_spec.get('max_loop_iterations') or 3,
        )
    return _build_node(root_spec)


def _build_user_content(with_env, prompt_text, attachment_ids, resume_only):
    parts = []
    txt = (prompt_text or '').strip()
    if not txt:
        txt = (
            "Approval granted by human user. Proceed with executing the previously requested action."
            if resume_only
            else "Review the attached context."
        )
    parts.append(types.Part(text=txt))

    if attachment_ids and not resume_only:
        def _load_atts(env):
            atts = env['ir.attachment'].browse([int(a) for a in attachment_ids if a]).exists()
            out = []
            for att in atts:
                raw = att.raw or b''
                if raw and len(raw) <= 20 * 1024 * 1024:
                    out.append({
                        'name': att.name,
                        'mimetype': att.mimetype or 'application/octet-stream',
                        'raw': raw,
                    })
            return out

        for att_info in with_env(_load_atts):
            mime = att_info['mimetype']
            if mime.startswith(('image/', 'audio/', 'video/')) or mime == 'application/pdf':
                parts.append(types.Part(
                    inline_data=types.Blob(data=att_info['raw'], mime_type=mime)
                ))
            elif mime.startswith('text/') or mime in ('application/json', 'application/xml'):
                try:
                    decoded = att_info['raw'].decode('utf-8', errors='replace')[:24000]
                    parts.append(types.Part(text=f"\n[Attachment: {att_info['name']}]\n{decoded}"))
                except Exception:
                    pass

    return types.Content(role='user', parts=parts)


def stream_adk_turn_events(
    *,
    with_env,
    ctx_data,
    human_uid,
    prompt_text='',
    attachment_ids=None,
    resume_only=False,
    start_ts=None,
    model_builder=None,
):
    """
    Execute a Workspace turn through Google ADK ``Runner.run_async()`` and yield Conduit SSE frames.

    Runs ADK events step-by-step on a dedicated event loop on the current thread so
    Odoo ORM/test cursors remain safe while never holding a DB transaction open across ``await``.
    """
    start_ts = start_ts or time.time()
    session_id = int(ctx_data['session_id'])
    app_name = 'ansis_ai_workspace'

    def _load_tree(env):
        session = env['ai.agent.session'].browse(session_id)
        human_user = env['res.users'].browse(int(human_uid))
        agent = session.agent_id
        viewing_block = ''
        if ctx_data.get('active_res_model') and ctx_data.get('active_res_id'):
            snap = env['ai.workspace.adapter'].get_record_context(
                ctx_data['active_res_model'],
                int(ctx_data['active_res_id']),
            )
            if snap:
                viewing_block = (
                    "\n\n---\n\n## CURRENT ODOO RECORD CONTEXT (Viewing)\n"
                    f"- Model: `{snap['res_model']}` (`{snap['model_label']}`)\n"
                    f"- Record ID: `{snap['res_id']}`\n"
                    f"- Display Name: **{snap['display_name']}**\n"
                    f"- Snapshot Fields: `{json.dumps(snap.get('fields', {}), default=str)}`"
                )
        return _load_agent_tree_spec(
            env,
            agent,
            human_user,
            session,
            prompt_text=prompt_text,
            viewing_block=viewing_block,
            model_override=ctx_data.get('model_override') or '',
        )

    root_spec = with_env(_load_tree)
    turn_state = {
        'pending_sse': [],
        'paused_approval': None,
        'total_in': 0,
        'total_cached': 0,
        'total_out': 0,
        'total_thought': 0,
        'usage_calls': [],
    }

    session_service = OdooSessionService(
        with_env=with_env,
        human_uid=human_uid,
        agent_uid=ctx_data['agent_id'],
        exclude_message_id=False if resume_only else ctx_data.get('user_msg_id', False),
        author_name=root_spec['adk_name'],
    )
    memory_service = OdooPgVectorMemoryService(
        with_env=with_env,
        human_uid=human_uid,
        provider_id=root_spec.get('provider_id'),
    )
    root_agent = _build_root_adk_agent(
        root_spec,
        with_env=with_env,
        session_id=session_id,
        human_uid=human_uid,
        memory_service=memory_service,
        app_name=app_name,
        turn_state=turn_state,
        model_builder=model_builder,
    )
    runner = Runner(
        app_name=app_name,
        agent=root_agent,
        session_service=session_service,
        memory_service=memory_service,
    )
    user_content = _build_user_content(with_env, prompt_text, attachment_ids, resume_only)
    run_config = RunConfig(streaming_mode=StreamingMode.SSE)

    last_interrupt_check = [0.0]

    def _should_stop():
        now_t = time.time()
        if now_t - last_interrupt_check[0] < 0.35:
            return False
        last_interrupt_check[0] = now_t
        return with_env(
            lambda env: bool(
                (rec := env['ai.agent.session'].browse(session_id).exists())
                and rec.interrupt_requested
            )
        )

    loop = asyncio.new_event_loop()
    agen = None
    abort_signal = asyncio.Event()
    interrupted = False
    streamed_partial_keys = set()
    final_text_segments = []
    final_thought_segments = []
    citations = []
    seen_citation_urls = set()

    try:
        # Ensure ADK session exists in OdooSessionService cache (hydrated from ai.agent.message)
        loop.run_until_complete(
            session_service.create_session(
                app_name=app_name,
                user_id=str(human_uid),
                session_id=str(session_id),
            )
        )
        agen = runner.run_async(
            user_id=str(human_uid),
            session_id=str(session_id),
            new_message=user_content,
            run_config=run_config,
            abort_signal=abort_signal,
        )

        while True:
            if _should_stop():
                interrupted = True
                abort_signal.set()
                break

            try:
                event = loop.run_until_complete(agen.__anext__())
            except StopAsyncIteration:
                break

            # Flush any pending tool_start / tool_result SSE frames emitted by callbacks/tools
            while turn_state['pending_sse']:
                ev_name, ev_payload = turn_state['pending_sse'].pop(0)
                yield _sse_frame(ev_name, ev_payload)

            if turn_state.get('paused_approval'):
                break

            ev_author = getattr(event, 'author', None) or ''
            if ev_author == 'user':
                continue

            ev_key = (getattr(event, 'invocation_id', '') or '', ev_author, getattr(event, 'branch', '') or '')
            is_partial = bool(getattr(event, 'partial', False))
            content = getattr(event, 'content', None)
            parts = getattr(content, 'parts', None) or []

            # Grounding citations if present
            gm = getattr(event, 'grounding_metadata', None)
            if gm:
                for chunk in getattr(gm, 'grounding_chunks', None) or []:
                    web = getattr(chunk, 'web', None)
                    url = getattr(web, 'uri', None) or getattr(web, 'url', None) if web else None
                    title = (getattr(web, 'title', None) if web else None) or url
                    if url and url not in seen_citation_urls:
                        seen_citation_urls.add(url)
                        cit = {'title': title, 'url': url}
                        citations.append(cit)
                        yield _sse_frame('citation', cit)

            step_text = []
            step_thoughts = []
            step_fcs = []
            for p in parts:
                p_txt = getattr(p, 'text', None)
                if p_txt:
                    if getattr(p, 'thought', False):
                        step_thoughts.append(p_txt)
                    else:
                        step_text.append(p_txt)
                fc = getattr(p, 'function_call', None)
                if fc and getattr(fc, 'name', None):
                    step_fcs.append({
                        'id': getattr(fc, 'id', None) or f"adk_fc_{uuid.uuid4().hex[:8]}",
                        'type': 'function',
                        'function': {
                            'name': fc.name,
                            'arguments': json.dumps(getattr(fc, 'args', None) or {}, default=str),
                        },
                    })

            if is_partial:
                if step_thoughts or step_text:
                    streamed_partial_keys.add(ev_key)
                for th in step_thoughts:
                    final_thought_segments.append(th)
                    yield _sse_frame('thought', {'text': th})
                for tx in step_text:
                    yield _sse_frame('token', {'text': tx})
                continue

            # Consolidated (non-partial) event from ADK
            already_streamed = ev_key in streamed_partial_keys
            streamed_partial_keys.discard(ev_key)

            joined_thought = ''.join(step_thoughts)
            joined_text = ''.join(step_text)

            if joined_thought and not already_streamed:
                final_thought_segments.append(joined_thought)
                yield _sse_frame('thought', {'text': joined_thought})

            if step_fcs:
                # Persist intermediate assistant tool-call step before ADK runs the tools
                def _save_tc_msg(env):
                    sess = env['ai.agent.session'].browse(session_id)
                    sess.append_message(
                        role='assistant',
                        content=joined_text,
                        tool_calls=step_fcs,
                        thinking_content=joined_thought,
                        metadata={'runtime': 'adk', 'author': ev_author, 'model': root_spec['chat_model']},
                        user_id=ctx_data['agent_id'],
                    )

                with_env(_save_tc_msg)
                if joined_text and not already_streamed:
                    yield _sse_frame('token', {'text': joined_text})
                continue

            if joined_text:
                final_text_segments.append(joined_text)
                if not already_streamed:
                    yield _sse_frame('token', {'text': joined_text})

        # Flush any trailing SSE events
        while turn_state['pending_sse']:
            ev_name, ev_payload = turn_state['pending_sse'].pop(0)
            yield _sse_frame(ev_name, ev_payload)

    except Exception as exc:
        _logger.error("Google ADK streaming error: %s", exc, exc_info=True)
        yield _sse_frame('error', {'message': _("Google ADK streaming failed: %s") % str(exc)})
        return
    finally:
        if agen is not None:
            try:
                loop.run_until_complete(agen.aclose())
            except Exception:
                pass
        try:
            loop.close()
        except Exception:
            pass

    if turn_state.get('paused_approval'):
        paused_app = turn_state['paused_approval']
        yield _sse_frame('approval_required', {'approval': paused_app})
        yield _sse_frame('done', {
            'session_id': session_id,
            'interrupted': False,
            'paused_for_approval': True,
            'approval': paused_app,
        })
        return

    final_assistant_text = '\n\n'.join(final_text_segments) if len(final_text_segments) > 1 else ''.join(final_text_segments)
    final_thought_text = ''.join(final_thought_segments)

    if interrupted:
        def _save_interrupted(env):
            sess = env['ai.agent.session'].browse(session_id)
            if final_assistant_text or final_thought_text:
                sess.append_message(
                    role='assistant',
                    content=final_assistant_text,
                    thinking_content=final_thought_text,
                    citations=citations,
                    metadata={'interrupted': True, 'runtime': 'adk', 'model': root_spec['chat_model']},
                    user_id=ctx_data['agent_id'],
                )
            sess.write({'interrupt_requested': False})

        with_env(_save_interrupted)
        yield _sse_frame('done', {
            'session_id': session_id,
            'interrupted': True,
            'paused_for_approval': False,
        })
        return

    def _save_final_and_usage(env):
        sess = env['ai.agent.session'].browse(session_id)
        duration_ms = int((time.time() - start_ts) * 1000)
        usage_calls = turn_state['usage_calls']
        primary_model = (
            usage_calls[-1]['model_name']
            if usage_calls
            else strip_litellm_prefix(root_spec['chat_model'])
        )
        msg = sess.append_message(
            role='assistant',
            content=final_assistant_text,
            thinking_content=final_thought_text,
            citations=citations,
            metadata={'runtime': 'adk', 'model': primary_model},
            user_id=ctx_data['agent_id'],
        )
        msg.write({
            'duration_ms': duration_ms,
            'model_name': primary_model,
        })
        sess.write({'interrupt_requested': False})

        total_cost = 0.0
        total_in = turn_state['total_in']
        total_out = turn_state['total_out']
        total_thought = turn_state['total_thought']

        if 'ai.usage.log' in env and usage_calls:
            # Record per-model call in ai.usage.log (essential for multi-agent heterogeneous pipelines)
            for idx, call in enumerate(usage_calls):
                rec = env['ai.usage.log'].record_usage(
                    user_id=human_uid,
                    model_name=call['model_name'],
                    input_tokens=call['input_tokens'],
                    cached_input_tokens=call['cached_input_tokens'],
                    output_tokens=call['output_tokens'],
                    thought_tokens=call['thought_tokens'],
                    total_tokens=call['total_tokens'],
                    session_id=sess.id,
                    message_id=msg.id if idx == len(usage_calls) - 1 else False,
                    agent_id=call['agent_id'],
                    provider_id=call['provider_id'],
                    provider_type=call['provider_type'],
                    company_id=ctx_data['company_id'],
                    res_model=ctx_data.get('active_res_model') or False,
                    res_id=ctx_data.get('active_res_id') or False,
                    duration_ms=duration_ms if idx == len(usage_calls) - 1 else 0,
                )
                total_cost += float(rec.estimated_cost_usd or 0.0)
            # Keep total aggregated metrics visible on the final message pill
            if len(usage_calls) > 1:
                msg.write({
                    'input_tokens': total_in,
                    'output_tokens': total_out,
                    'thought_tokens': total_thought,
                    'token_count': total_in + total_out + total_thought,
                    'estimated_cost_usd': round(total_cost, 6),
                })

        return {
            'message_id': msg.id,
            'cost_usd': round(total_cost, 6),
            'duration_ms': duration_ms,
            'model_name': primary_model,
            'input_tokens': total_in,
            'output_tokens': total_out,
            'thought_tokens': total_thought,
        }

    meta = with_env(_save_final_and_usage)
    yield _sse_frame('done', {
        'session_id': session_id,
        'message_id': meta['message_id'],
        'interrupted': False,
        'paused_for_approval': False,
        'model_name': meta['model_name'],
        'duration_ms': meta['duration_ms'],
        'cost_usd': meta['cost_usd'],
        'usage': {
            'input_tokens': meta['input_tokens'],
            'output_tokens': meta['output_tokens'],
            'thought_tokens': meta['thought_tokens'],
            'total_tokens': meta['input_tokens'] + meta['output_tokens'] + meta['thought_tokens'],
            'cost_usd': meta['cost_usd'],
        },
    })
