# -*- coding: utf-8 -*-
import json
import logging
from typing import Optional
from odoo.api import Environment

try:
    from fastapi import APIRouter, Depends, HTTPException, status
    from fastapi.responses import StreamingResponse
    from odoo.addons.fastapi.dependencies import authenticated_env
except ImportError:
    # Graceful fallback if fastapi addon is not loaded
    APIRouter = None
    authenticated_env = None
    StreamingResponse = None

from .schemas import (
    AgentChatRequest,
    AgentChatResponse,
    ToolExecuteRequest,
    ToolExecuteResponse,
    SessionHistoryResponse,
    SessionMessageItem,
)

_logger = logging.getLogger(__name__)

if APIRouter:
    agent_router = APIRouter(prefix="/ai/agent", tags=["AI Virtual Agents"])

    @agent_router.post("/chat", response_model=AgentChatResponse, summary="Send Message / Enqueue Agent Run")
    def api_agent_chat(
        payload: AgentChatRequest,
        env: Environment = Depends(authenticated_env)
    ):
        """
        Enqueue an asynchronous AI agent execution run.
        """
        agent = env['res.users'].browse(payload.agent_id).exists()
        if not agent or not agent.is_ai_agent:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Agent ID {payload.agent_id} is not a valid AI Virtual Agent."
            )

        human_user = env.user
        session = None
        if payload.session_id:
            session = env['ai.agent.session'].browse(payload.session_id).exists()

        if not session:
            session = env['ai.agent.session'].create({
                'name': f"FastAPI Session: {agent.name} - {human_user.name}",
                'user_id': human_user.id,
                'agent_id': agent.id,
                'channel_id': payload.channel_id or False,
                'state': 'active',
            })

        session.append_message(
            role='user',
            content=payload.message,
            user_id=human_user.id
        )

        env['ai.agent.processor'].with_delay().process_agent_message_job(
            session_id=session.id,
            channel_id=payload.channel_id or False,
            human_user_id=human_user.id,
            agent_user_id=agent.id,
            user_message=payload.message
        )

        return AgentChatResponse(
            success=True,
            session_id=session.id,
            message="AI Agent reasoning job has been enqueued asynchronously.",
            status="enqueued"
        )

    @agent_router.post("/chat/stream", summary="Live Token-by-Token Streaming (SSE)")
    def api_agent_chat_stream(
        payload: AgentChatRequest,
        env: Environment = Depends(authenticated_env)
    ):
        """
        Stream agent reasoning and final answer live word-by-word using Server-Sent Events (SSE).
        """
        agent = env['res.users'].browse(payload.agent_id).exists()
        if not agent or not agent.is_ai_agent:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Agent ID {payload.agent_id} not found."
            )

        provider = agent.agent_provider_id or env['llm.provider'].search([('active', '=', True)], limit=1)
        if not provider:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="No active LLM Provider configured."
            )

        human_user = env.user
        session = None
        if payload.session_id:
            session = env['ai.agent.session'].browse(payload.session_id).exists()

        if not session:
            session = env['ai.agent.session'].create({
                'name': f"Stream Session: {agent.name} - {human_user.name}",
                'user_id': human_user.id,
                'agent_id': agent.id,
                'state': 'active',
            })

        session.append_message(role='user', content=payload.message, user_id=human_user.id)

        system_prompt = agent.build_system_prompt(human_user, session=session, query_text=payload.message)
        tools = agent.get_openai_tools()
        history = session.get_history(limit=20)
        messages = [{"role": "system", "content": system_prompt}] + history

        def event_generator():
            try:
                # 1. Initial Notification Event
                yield f"event: start\ndata: {json.dumps({'session_id': session.id, 'agent': agent.name})}\n\n"

                # 2. Synchronous reasoning step with tool handling
                step = 1
                max_steps = agent.agent_max_steps or 5

                while step <= max_steps:
                    res = provider.chat_completion(messages=messages, tools=tools if tools else None)
                    content = res.get('content') or ""
                    tool_calls = res.get('tool_calls') or []

                    if tool_calls:
                        messages.append({'role': 'assistant', 'content': content, 'tool_calls': tool_calls})
                        session.append_message(role='assistant', content=content, tool_calls=tool_calls, user_id=agent.id)

                        for tc in tool_calls:
                            fn_name = tc.get('function', {}).get('name')
                            fn_args = tc.get('function', {}).get('arguments', '{}')
                            yield f"event: tool_call\ndata: {json.dumps({'tool': fn_name, 'args': fn_args})}\n\n"

                            skill = env['ai.skill'].search([('code', '=', fn_name), ('active', '=', True)], limit=1)
                            if not skill:
                                tool_res = {"error": f"Skill '{fn_name}' not found."}
                            else:
                                parsed = json.loads(fn_args) if isinstance(fn_args, str) else fn_args
                                tool_res = skill.execute(parsed, human_user=human_user, agent_user=agent, session=session)

                            tool_res_str = json.dumps(tool_res, default=str)
                            messages.append({'role': 'tool', 'tool_call_id': tc.get('id'), 'content': tool_res_str})
                            session.append_message(role='tool', content=tool_res_str, tool_call_id=tc.get('id'), user_id=agent.id)
                            yield f"event: tool_result\ndata: {json.dumps({'tool': fn_name, 'result': tool_res})}\n\n"

                        step += 1
                    else:
                        # Stream the final response words
                        session.append_message(role='assistant', content=content, user_id=agent.id)
                        words = content.split(' ')
                        for i, word in enumerate(words):
                            space = " " if i < len(words) - 1 else ""
                            yield f"event: message\ndata: {json.dumps({'delta': word + space})}\n\n"
                        break

                yield f"event: done\ndata: {json.dumps({'session_id': session.id, 'status': 'completed'})}\n\n"

            except Exception as e:
                _logger.error("FastAPI streaming error: %s", e, exc_info=True)
                yield f"event: error\ndata: {json.dumps({'error': str(e)})}\n\n"

        return StreamingResponse(event_generator(), media_type="text/event-stream")

    @agent_router.post("/tools/execute", response_model=ToolExecuteResponse, summary="Execute AI Skill / Tool")
    def api_execute_tool(
        payload: ToolExecuteRequest,
        env: Environment = Depends(authenticated_env)
    ):
        """
        Directly execute an Odoo skill in the human user's context.
        """
        skill = env['ai.skill'].search([('code', '=', payload.tool_name), ('active', '=', True)], limit=1)
        if not skill:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Skill '{payload.tool_name}' not found."
            )

        agent_user = env['res.users'].browse(payload.agent_id).exists() if payload.agent_id else None
        session = env['ai.agent.session'].browse(payload.session_id).exists() if payload.session_id else None

        result = skill.execute(
            payload.arguments,
            human_user=env.user,
            agent_user=agent_user,
            session=session
        )

        return ToolExecuteResponse(
            success=result.get('success', False),
            result=result.get('result'),
            error=result.get('error'),
            approval_required=result.get('approval_required', False),
            approval_id=result.get('approval_id')
        )

    @agent_router.get("/session/{session_id}/history", response_model=SessionHistoryResponse, summary="Get Session History")
    def api_get_session_history(
        session_id: int,
        limit: int = 50,
        env: Environment = Depends(authenticated_env)
    ):
        """
        Retrieve messages for a given session.
        """
        session = env['ai.agent.session'].browse(session_id).exists()
        if not session:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Session {session_id} not found."
            )

        if session.user_id.id != env.uid and not env.user.has_group('ansis_ai_base.group_ai_agent_manager'):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access Denied."
            )

        messages = env['ai.agent.message'].search([
            ('session_id', '=', session.id)
        ], order='id asc', limit=limit)

        items = [
            SessionMessageItem(
                id=m.id,
                role=m.role,
                content=m.content or "",
                tool_call_id=m.tool_call_id,
                tool_calls=json.loads(m.tool_calls_json) if m.tool_calls_json else None,
                create_date=str(m.create_date) if m.create_date else None
            )
            for m in messages
        ]

        return SessionHistoryResponse(
            success=True,
            session_id=session.id,
            messages=items
        )
else:
    agent_router = None
