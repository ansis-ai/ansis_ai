# -*- coding: utf-8 -*-
import json
import logging
from odoo import api, fields, models, _
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

GEMINI_MODEL_CATALOG = [
    {
        'id': 'gemini-4-hydrogen',
        'name': 'Gemini 4 Hydrogen',
        'tier': 'Balanced (Default)',
        'context': '1M',
    },
    {
        'id': 'gemini-4-neon',
        'name': 'Gemini 4 Neon',
        'tier': 'Fast Frontier Intelligence',
        'context': '1M',
    },
    {
        'id': 'gemini-4-carbon',
        'name': 'Gemini 4 Carbon',
        'tier': 'Deepest Reasoning',
        'context': '1M',
    },
    {
        'id': 'gemini-3.5-flash-lite',
        'name': 'Gemini 3.5 Flash-Lite',
        'tier': 'Ultra-Fast / Low Cost',
        'context': '1M',
    },
]


class LLMProviderGemini(models.Model):
    _inherit = 'llm.provider'

    provider_type = fields.Selection(
        selection_add=[('gemini', 'Google Gemini (Interactions API)')],
        ondelete={'gemini': 'set default'},
    )
    gemini_store_interactions = fields.Boolean(
        string="Store Interactions on Google Servers",
        default=False,
        help="Default False: Odoo PostgreSQL stores full chat history (zero server retention). "
             "Enable to use previous_interaction_id chaining.",
    )
    gemini_enable_search = fields.Boolean(
        string="Default Google Search Grounding",
        default=False,
        help="Enable built-in Google Search grounding with citations by default for this provider.",
    )
    gemini_thinking_level = fields.Selection([
        ('minimal', 'Minimal'),
        ('low', 'Low'),
        ('medium', 'Medium'),
        ('high', 'High'),
    ], string="Thinking Level", default='medium')

    @api.model
    def get_gemini_model_catalog(self):
        return list(GEMINI_MODEL_CATALOG)

    def _get_genai_client(self, api_key):
        try:
            from google import genai
        except ImportError as e:
            raise UserError(_(
                "Python package 'google-genai' (>= 3.8.0) is not installed in this Odoo environment: %s"
            ) % e)
        return genai.Client(api_key=api_key)

    def test_provider_key(self, raw_key):
        self.ensure_one()
        if self.provider_type == 'gemini':
            return self.test_gemini_key(raw_key)
        return super().test_provider_key(raw_key)

    def _convert_tools_to_interactions(self, tools, enable_web_search=False):
        out = []
        for t in tools or []:
            if t.get('type') == 'function' and isinstance(t.get('function'), dict):
                fn = t['function']
                out.append({
                    'type': 'function',
                    'name': fn.get('name'),
                    'description': fn.get('description', ''),
                    'parameters': fn.get('parameters') or {'type': 'object', 'properties': {}},
                })
            elif t.get('type') in ('function', 'google_search'):
                out.append(t)
        if enable_web_search and not any(t.get('type') == 'google_search' for t in out):
            out.append({'type': 'google_search'})
        return out

    def _build_interactions_input(self, messages, attachments=None, client=None, incremental_only=False):
        """
        Convert normalized OpenAI-style history + ir.attachment records into
        Gemini Interactions API ``input`` (list of StepParam dicts).
        """
        system_parts = []
        steps = []
        tool_name_by_id = {}

        for m in messages or []:
            role = m.get('role')
            content = m.get('content') or ''
            if role == 'system':
                if content.strip():
                    system_parts.append(content.strip())
                continue
            if role == 'user':
                steps.append({
                    'type': 'user_input',
                    'content': [{'type': 'text', 'text': content}],
                })
            elif role == 'assistant':
                if content:
                    steps.append({
                        'type': 'model_output',
                        'content': [{'type': 'text', 'text': content}],
                    })
                for tc in m.get('tool_calls') or []:
                    fn = tc.get('function', {})
                    raw_args = fn.get('arguments', {})
                    if isinstance(raw_args, str):
                        try:
                            parsed_args = json.loads(raw_args) if raw_args else {}
                        except Exception:
                            parsed_args = {'raw': raw_args}
                    else:
                        parsed_args = raw_args or {}
                    tc_id = tc.get('id') or f"call_{len(steps)}"
                    tc_name = fn.get('name') or ''
                    tool_name_by_id[tc_id] = tc_name
                    steps.append({
                        'type': 'function_call',
                        'id': tc_id,
                        'name': tc_name,
                        'arguments': parsed_args,
                    })
            elif role == 'tool':
                call_id = m.get('tool_call_id') or ''
                fn_name = tool_name_by_id.get(call_id, '')
                step = {
                    'type': 'function_result',
                    'call_id': call_id,
                    'result': content,
                }
                if fn_name:
                    step['name'] = fn_name
                steps.append(step)

        # Attach multimodal blocks to the trailing user_input step
        if attachments:
            bridge = self.env['ai.gemini.file.bridge']
            media_blocks = []
            for att in attachments:
                block = bridge.attachment_to_content_block(att, client=client)
                if block:
                    media_blocks.append(block)
            if media_blocks:
                target_step = None
                for st in reversed(steps):
                    if st.get('type') == 'user_input':
                        target_step = st
                        break
                if target_step is None:
                    target_step = {'type': 'user_input', 'content': []}
                    steps.append(target_step)
                target_step['content'].extend(media_blocks)

        if incremental_only and steps:
            # When previous_interaction_id is supplied, only send trailing new user_input or function_result steps
            trailing = []
            for st in reversed(steps):
                if st.get('type') in ('user_input', 'function_result'):
                    trailing.insert(0, st)
                else:
                    break
            if trailing:
                steps = trailing

        return '\n\n'.join(system_parts).strip(), steps

    def _build_gemini_request_kwargs(
        self,
        messages,
        tools=None,
        attachments=None,
        client=None,
        model_override=None,
        enable_web_search=None,
        previous_interaction_id=None,
        stream=True,
        **kwargs,
    ):
        self.ensure_one()
        model_name = model_override or self.chat_model or 'gemini-4-hydrogen'
        use_search = self.gemini_enable_search if enable_web_search is None else bool(enable_web_search)
        use_store = bool(self.gemini_store_interactions)
        incremental = bool(use_store and previous_interaction_id)

        system_instruction, input_steps = self._build_interactions_input(
            messages,
            attachments=attachments,
            client=client,
            incremental_only=incremental,
        )

        gen_cfg = {
            'temperature': kwargs.get('temperature', self.temperature),
            'max_output_tokens': kwargs.get('max_tokens', self.max_tokens),
            'thinking_level': self.gemini_thinking_level or 'medium',
            'thinking_summaries': 'auto',
        }
        interaction_tools = self._convert_tools_to_interactions(tools, enable_web_search=use_search)

        req = {
            'model': model_name,
            'input': input_steps if input_steps else [{'type': 'user_input', 'content': [{'type': 'text', 'text': ''}]}],
            'generation_config': gen_cfg,
            'store': use_store,
            'stream': stream,
        }
        if system_instruction:
            req['system_instruction'] = system_instruction
        if interaction_tools:
            req['tools'] = interaction_tools
        if incremental:
            req['previous_interaction_id'] = previous_interaction_id
        return req

    def chat_completion(self, messages, tools=None, tool_choice='auto', **kwargs):
        self.ensure_one()
        if self.provider_type != 'gemini':
            return super().chat_completion(messages, tools=tools, tool_choice=tool_choice, **kwargs)

        text_parts = []
        thought_parts = []
        tool_calls = []
        citations = []
        usage = {'prompt_tokens': 0, 'completion_tokens': 0, 'thought_tokens': 0, 'total_tokens': 0}
        interaction_id = None

        for ev in self.chat_completion_stream(messages, tools=tools, **kwargs):
            ev_type = ev.get('type')
            if ev_type == 'token':
                text_parts.append(ev.get('text') or '')
            elif ev_type == 'thought':
                thought_parts.append(ev.get('text') or '')
            elif ev_type == 'tool_call':
                tool_calls.append(ev['tool_call'])
            elif ev_type == 'citation':
                citations.append(ev['citation'])
            elif ev_type == 'usage':
                usage.update(ev.get('usage') or {})
                interaction_id = ev.get('interaction_id') or interaction_id
            elif ev_type == 'done':
                interaction_id = ev.get('interaction_id') or interaction_id

        return {
            'role': 'assistant',
            'content': ''.join(text_parts),
            'thought': ''.join(thought_parts),
            'tool_calls': tool_calls,
            'citations': citations,
            'interaction_id': interaction_id,
            'finish_reason': 'tool_calls' if tool_calls else 'stop',
            'usage': usage,
        }

    def chat_completion_stream(self, messages, tools=None, attachments=None, **kwargs):
        self.ensure_one()
        if self.provider_type != 'gemini':
            yield from super().chat_completion_stream(messages, tools=tools, attachments=attachments, **kwargs)
            return

        human_user = kwargs.get('human_user') or self.env.user
        api_key = kwargs.get('api_key') or self.resolve_api_key(user=human_user)
        client = self._get_genai_client(api_key)
        should_stop = kwargs.get('should_stop')

        req_kwargs = self._build_gemini_request_kwargs(
            messages=messages,
            tools=tools,
            attachments=attachments,
            client=client,
            model_override=kwargs.get('model_override'),
            enable_web_search=kwargs.get('enable_web_search'),
            previous_interaction_id=kwargs.get('previous_interaction_id'),
            stream=True,
            **{k: v for k, v in kwargs.items() if k in ('temperature', 'max_tokens')},
        )

        text_chunks = []
        thought_chunks = []
        citations = []
        seen_citation_urls = set()
        tool_calls = []
        pending_fc_by_index = {}
        interaction_id = None
        usage = {'prompt_tokens': 0, 'completion_tokens': 0, 'thought_tokens': 0, 'total_tokens': 0}

        try:
            stream_iter = client.interactions.create(**req_kwargs)
            for event in stream_iter:
                if should_stop and should_stop():
                    break
                ev_type = getattr(event, 'event_type', None)

                if ev_type == 'interaction.created':
                    inter = getattr(event, 'interaction', None)
                    if inter and getattr(inter, 'id', None):
                        interaction_id = inter.id

                elif ev_type == 'step.start':
                    idx = getattr(event, 'index', 0)
                    step = getattr(event, 'step', None)
                    if step and getattr(step, 'type', None) == 'function_call':
                        pending_fc_by_index[idx] = {
                            'id': getattr(step, 'id', None) or f"call_{idx}",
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
                            text_chunks.append(txt)
                            yield {'type': 'token', 'text': txt}
                    elif d_type == 'thought_summary':
                        content = getattr(delta, 'content', None)
                        txt = getattr(content, 'text', '') if content else ''
                        if txt:
                            thought_chunks.append(txt)
                            yield {'type': 'thought', 'text': txt}
                    elif d_type == 'arguments_delta':
                        arg_piece = getattr(delta, 'arguments', '') or ''
                        if idx in pending_fc_by_index and arg_piece:
                            pending_fc_by_index[idx]['arg_chunks'].append(arg_piece)
                    elif d_type == 'text_annotation_delta':
                        for ann in getattr(delta, 'annotations', None) or []:
                            url = getattr(ann, 'url', None)
                            title = getattr(ann, 'title', None) or url
                            if url and url not in seen_citation_urls:
                                seen_citation_urls.add(url)
                                cit = {'title': title, 'url': url}
                                citations.append(cit)
                                yield {'type': 'citation', 'citation': cit}

                elif ev_type == 'step.stop':
                    idx = getattr(event, 'index', 0)
                    fc = pending_fc_by_index.pop(idx, None)
                    if fc:
                        args_val = fc.get('arguments')
                        if fc['arg_chunks']:
                            raw_joined = ''.join(fc['arg_chunks'])
                            args_str = raw_joined
                        elif isinstance(args_val, dict):
                            args_str = json.dumps(args_val)
                        else:
                            args_str = json.dumps(args_val or {})
                        tc_obj = {
                            'id': fc['id'],
                            'type': 'function',
                            'function': {
                                'name': fc['name'],
                                'arguments': args_str,
                            },
                        }
                        tool_calls.append(tc_obj)
                        yield {'type': 'tool_call', 'tool_call': tc_obj}

                elif ev_type == 'interaction.completed':
                    inter = getattr(event, 'interaction', None)
                    if inter:
                        interaction_id = getattr(inter, 'id', None) or interaction_id
                        u = getattr(inter, 'usage', None)
                        if u:
                            in_tok = int(getattr(u, 'total_input_tokens', 0) or 0)
                            out_tok = int(getattr(u, 'total_output_tokens', 0) or 0)
                            th_tok = int(getattr(u, 'total_thought_tokens', 0) or 0)
                            tot_tok = int(getattr(u, 'total_tokens', 0) or (in_tok + out_tok + th_tok))
                            usage = {
                                'prompt_tokens': in_tok,
                                'completion_tokens': out_tok,
                                'thought_tokens': th_tok,
                                'total_tokens': tot_tok,
                            }
                            yield {'type': 'usage', 'usage': usage, 'interaction_id': interaction_id}

                        # Fallback scan on completed steps for citations / tool calls not streamed via deltas
                        seen_fc_ids = {tc['id'] for tc in tool_calls}
                        for s_idx, step in enumerate(getattr(inter, 'steps', None) or []):
                            s_type = getattr(step, 'type', None)
                            if s_type == 'function_call':
                                fc_id = getattr(step, 'id', None) or f"call_{s_idx}"
                                if fc_id not in seen_fc_ids:
                                    seen_fc_ids.add(fc_id)
                                    tc_obj = {
                                        'id': fc_id,
                                        'type': 'function',
                                        'function': {
                                            'name': getattr(step, 'name', '') or '',
                                            'arguments': json.dumps(getattr(step, 'arguments', None) or {}),
                                        },
                                    }
                                    tool_calls.append(tc_obj)
                                    yield {'type': 'tool_call', 'tool_call': tc_obj}
                            elif s_type == 'model_output':
                                for blk in getattr(step, 'content', None) or []:
                                    for ann in getattr(blk, 'annotations', None) or []:
                                        url = getattr(ann, 'url', None)
                                        title = getattr(ann, 'title', None) or url
                                        if url and url not in seen_citation_urls:
                                            seen_citation_urls.add(url)
                                            cit = {'title': title, 'url': url}
                                            citations.append(cit)
                                            yield {'type': 'citation', 'citation': cit}

            # Flush any pending function calls if stream aborted cleanly at step boundary
            for idx, fc in list(pending_fc_by_index.items()):
                args_str = ''.join(fc['arg_chunks']) if fc['arg_chunks'] else json.dumps(fc.get('arguments') or {})
                tc_obj = {
                    'id': fc['id'],
                    'type': 'function',
                    'function': {'name': fc['name'], 'arguments': args_str},
                }
                tool_calls.append(tc_obj)
                yield {'type': 'tool_call', 'tool_call': tc_obj}

            yield {
                'type': 'done',
                'content': ''.join(text_chunks),
                'thought': ''.join(thought_chunks),
                'tool_calls': tool_calls,
                'citations': citations,
                'usage': usage,
                'interaction_id': interaction_id,
            }
        except Exception as e:
            _logger.error("Gemini Interactions API error on provider [%s]: %s", self.name, e, exc_info=True)
            raise UserError(_("Gemini request failed: %s") % str(e))

    def generate_embedding(self, text):
        self.ensure_one()
        if self.provider_type != 'gemini':
            return super().generate_embedding(text)

        api_key = self.resolve_api_key(user=self.env.user)
        client = self._get_genai_client(api_key)
        model_name = self.embedding_model or 'gemini-embedding-2'
        try:
            res = client.models.embed_content(
                model=model_name,
                contents=text,
                config={'output_dimensionality': self.embedding_dimension or 1536},
            )
            embeddings = getattr(res, 'embeddings', None) or []
            if not embeddings or not getattr(embeddings[0], 'values', None):
                raise UserError(_("Gemini returned an empty embedding vector."))
            return list(embeddings[0].values)
        except Exception as e:
            _logger.error("Gemini embedding failed on provider [%s]: %s", self.name, e)
            raise UserError(_("Failed to generate Gemini embedding: %s") % str(e))

    def test_gemini_key(self, raw_key):
        """Verify an explicit Gemini API key with a minimal Interactions API ping."""
        self.ensure_one()
        client = self._get_genai_client(raw_key)
        model_name = self.chat_model or 'gemini-4-hydrogen'
        interaction = client.interactions.create(
            model=model_name,
            input="Reply with OK.",
            generation_config={'max_output_tokens': 16, 'thinking_level': 'minimal'},
            store=False,
        )
        return {
            'ok': True,
            'model': model_name,
            'reply': getattr(interaction, 'output_text', 'OK') or 'OK',
        }

    def action_test_connection(self):
        self.ensure_one()
        if self.provider_type != 'gemini':
            return super().action_test_connection()
        key = self.resolve_api_key(user=self.env.user)
        res = self.test_gemini_key(key)
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _("Gemini Connection Successful"),
                'message': _("Response from %s (%s): %s") % (self.name, res['model'], res['reply']),
                'type': 'success',
                'sticky': False,
            },
        }
