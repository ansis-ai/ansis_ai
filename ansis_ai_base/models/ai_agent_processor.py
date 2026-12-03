# -*- coding: utf-8 -*-
import json
import logging
import time
from odoo import models, fields, api, _
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class AIAgentProcessor(models.AbstractModel):
    _name = 'ai.agent.processor'
    _description = 'AI Agent Asynchronous Processing Engine'

    def process_agent_message_job(self, session_id, channel_id, human_user_id, agent_user_id, user_message):
        """
        Main asynchronous job executing the autonomous reasoning loop.
        """
        start_time = time.time()
        env = self.env
        session = env['ai.agent.session'].browse(session_id).exists()
        agent = env['res.users'].browse(agent_user_id).exists()
        human_user = env['res.users'].browse(human_user_id).exists()
        channel = env['discuss.channel'].browse(channel_id).exists() if channel_id else False

        if not session or not agent or not human_user:
            _logger.error("Invalid session, agent, or user in process_agent_message_job.")
            return

        run = env['ai.agent.run'].create({
            'session_id': session.id,
            'agent_id': agent.id,
            'human_user_id': human_user.id,
            'status': 'running',
        })

        provider = agent.agent_provider_id
        if not provider:
            provider = env['llm.provider'].search([('active', '=', True)], limit=1)

        if not provider:
            err_msg = "No active LLM Provider configured for AI Agent processing."
            _logger.error(err_msg)
            run.write({'status': 'failed', 'error_message': err_msg})
            if channel:
                channel.message_post(
                    body=f"⚠️ *System Error*: {err_msg}",
                    message_type='comment',
                    subtype_xmlid='mail.mt_comment',
                    author_id=agent.partner_id.id,
                )
            return

        system_prompt_text = agent.build_system_prompt(human_user, session=session, query_text=user_message)
        tools = agent.get_openai_tools()

        run.add_step_log(
            step_number=0,
            step_type='system_prompt',
            input_data=f"User Query: {user_message}",
            output_data=system_prompt_text[:1000] + "... (truncated)",
        )

        history = session.get_history(limit=20)
        messages = [{"role": "system", "content": system_prompt_text}] + history

        max_steps = agent.agent_max_steps or 5
        current_step = 1
        total_prompt_tokens = 0
        total_completion_tokens = 0
        final_answer = ""

        try:
            while current_step <= max_steps:
                step_start = time.time()
                _logger.info("Executing Agent [%s] Reasoning Step %s/%s", agent.name, current_step, max_steps)

                completion = provider.chat_completion(
                    messages=messages,
                    tools=tools if tools else None,
                )
                step_duration = time.time() - step_start

                usage = completion.get('usage', {})
                total_prompt_tokens += usage.get('prompt_tokens', 0)
                total_completion_tokens += usage.get('completion_tokens', 0)

                assistant_content = completion.get('content') or ""
                tool_calls = completion.get('tool_calls') or []

                run.add_step_log(
                    step_number=current_step,
                    step_type='llm_call',
                    input_data=json.dumps(messages[-3:] if len(messages) > 3 else messages),
                    output_data=f"Content: {assistant_content}\nTool Calls: {json.dumps(tool_calls)}",
                    duration=step_duration,
                )

                if tool_calls:
                    messages.append({
                        'role': 'assistant',
                        'content': assistant_content,
                        'tool_calls': tool_calls,
                    })
                    session.append_message(
                        role='assistant',
                        content=assistant_content,
                        tool_calls=tool_calls,
                        user_id=agent.id
                    )

                    for tool_call in tool_calls:
                        tool_id = tool_call.get('id')
                        fn_name = tool_call.get('function', {}).get('name')
                        fn_args_raw = tool_call.get('function', {}).get('arguments', '{}')

                        tool_start = time.time()
                        _logger.info("Agent [%s] calling skill '%s' with args: %s", agent.name, fn_name, fn_args_raw)

                        skill = env['ai.skill'].search([('code', '=', fn_name), ('active', '=', True)], limit=1)
                        if not skill:
                            tool_result_str = json.dumps({"success": False, "error": f"Tool '{fn_name}' not found."})
                        else:
                            try:
                                fn_args = json.loads(fn_args_raw) if isinstance(fn_args_raw, str) else fn_args_raw
                            except Exception:
                                fn_args = {}

                            result_dict = skill.execute(
                                fn_args,
                                human_user=human_user,
                                agent_user=agent,
                                session=session
                            )
                            tool_result_str = json.dumps(result_dict, default=str)

                        tool_duration = time.time() - tool_start

                        run.add_step_log(
                            step_number=current_step,
                            step_type='tool_call',
                            input_data=f"Tool: {fn_name}\nArgs: {fn_args_raw}",
                            output_data=tool_result_str[:1500],
                            duration=tool_duration,
                        )

                        messages.append({
                            'role': 'tool',
                            'tool_call_id': tool_id,
                            'content': tool_result_str,
                        })
                        session.append_message(
                            role='tool',
                            content=tool_result_str,
                            tool_call_id=tool_id,
                            user_id=agent.id
                        )

                    current_step += 1
                    continue

                else:
                    final_answer = assistant_content
                    session.append_message(
                        role='assistant',
                        content=final_answer,
                        user_id=agent.id
                    )
                    break

            if not final_answer and current_step > max_steps:
                final_answer = _("I reached the maximum number of reasoning steps (%s) before completing the task.") % max_steps

            if channel and final_answer:
                channel.message_post(
                    body=final_answer,
                    message_type='comment',
                    subtype_xmlid='mail.mt_comment',
                    author_id=agent.partner_id.id,
                )
                run.add_step_log(
                    step_number=current_step,
                    step_type='reply',
                    input_data=f"Channel ID: {channel.id}",
                    output_data=final_answer[:500],
                )

            total_duration = time.time() - start_time
            run.write({
                'status': 'completed',
                'steps': current_step,
                'prompt_tokens': total_prompt_tokens,
                'completion_tokens': total_completion_tokens,
                'total_tokens': total_prompt_tokens + total_completion_tokens,
                'duration': total_duration,
            })

            # Check if auto memory extraction enabled
            enable_memory = env['ir.config_parameter'].sudo().get_param('ansis_ai_agent.enable_auto_memory', 'True')
            if enable_memory in ('True', '1', True):
                self.with_delay().extract_memories_job(session.id, human_user.id, agent.id)

        except Exception as e:
            _logger.error("Exception during AI Agent processing loop: %s", e, exc_info=True)
            total_duration = time.time() - start_time
            run.write({
                'status': 'failed',
                'error_message': str(e),
                'duration': total_duration,
            })
            if channel:
                channel.message_post(
                    body=f"⚠️ *AI Agent Error*: {str(e)}",
                    message_type='comment',
                    subtype_xmlid='mail.mt_comment',
                    author_id=agent.partner_id.id,
                )

    def extract_memories_job(self, session_id, human_user_id, agent_user_id):
        """
        Analyze recent conversation turns and extract long-term user facts / preferences.
        """
        env = self.env
        session = env['ai.agent.session'].browse(session_id).exists()
        human_user = env['res.users'].browse(human_user_id).exists()
        agent = env['res.users'].browse(agent_user_id).exists()

        if not session or not human_user:
            return

        provider = agent.agent_provider_id if agent else None
        if not provider:
            provider = env['llm.provider'].search([('active', '=', True)], limit=1)

        if not provider:
            return

        messages = session.get_history(limit=8)
        if not messages:
            return

        convo_text = "\n".join([f"{m['role'].upper()}: {m['content']}" for m in messages if m.get('content')])

        extraction_prompt = [
            {
                "role": "system",
                "content": """You are an automated memory extraction agent.
Analyze the conversation below and extract any new permanent facts, personal preferences, project names, or critical requirements stated by the human USER.

Output strictly a JSON list of objects with the following schema:
[
  {"key": "topic_or_concept", "value": "exact fact or preference", "importance": 5.0}
]

Importance should be a float from 1.0 to 10.0 (10 being crucial business rules, 1 being casual trivia).
If no new facts or preferences are present, return an empty list: []
Do not return any markdown codeblocks or extra text, only valid JSON."""
            },
            {
                "role": "user",
                "content": f"Conversation:\n{convo_text}"
            }
        ]

        try:
            res = provider.chat_completion(extraction_prompt, max_tokens=1024, temperature=0.1)
            raw_content = res.get('content', '').strip()

            if raw_content.startswith('```'):
                lines = raw_content.splitlines()
                if lines[0].startswith('```'):
                    lines = lines[1:]
                if lines and lines[-1].startswith('```'):
                    lines = lines[:-1]
                raw_content = "\n".join(lines).strip()

            if raw_content:
                items = json.loads(raw_content)
                if isinstance(items, list):
                    for item in items:
                        if isinstance(item, dict) and item.get('key') and item.get('value'):
                            env['ai.agent.memory'].upsert_memory(
                                user_id=human_user.id,
                                key=str(item.get('key')),
                                value=str(item.get('value')),
                                importance=float(item.get('importance', 5.0)),
                                agent_id=agent.id if agent else None,
                                session_id=session.id
                            )
                    _logger.info("Successfully extracted %s memories for user %s", len(items), human_user.name)
        except Exception as e:
            _logger.warning("Memory extraction failed: %s", e)
