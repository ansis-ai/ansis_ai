# -*- coding: utf-8 -*-
import json
import logging
import requests
from odoo import models, fields, api, _
from odoo.exceptions import UserError
from . import crypto_utils

_logger = logging.getLogger(__name__)


def iter_openai_sse_stream(req_cfg, should_stop=None):
    """Stream OpenAI-compatible /chat/completions SSE with zero ORM/cursor dependencies."""
    endpoint = req_cfg['endpoint']
    headers = req_cfg['headers']
    payload = dict(req_cfg['payload'])
    timeout = req_cfg.get('timeout', 60)
    provider_name = req_cfg.get('provider_name', 'LLM Provider')

    resp = None
    try:
        resp = requests.post(endpoint, headers=headers, json=payload, timeout=timeout, stream=True)
        if resp.status_code == 400 and 'stream_options' in payload:
            # Some legacy OpenAI-compatible proxies reject stream_options
            resp.close()
            payload.pop('stream_options', None)
            resp = requests.post(endpoint, headers=headers, json=payload, timeout=timeout, stream=True)
        resp.raise_for_status()
    except requests.exceptions.RequestException as e:
        err_msg = f"LLM Provider [{provider_name}] stream failed: {str(e)}"
        if hasattr(e, 'response') and e.response is not None:
            err_msg += f" - Response: {e.response.text}"
        if resp is not None:
            resp.close()
        _logger.error(err_msg)
        raise UserError(err_msg)

    text_chunks = []
    thought_chunks = []
    tc_by_index = {}
    usage = {'prompt_tokens': 0, 'completion_tokens': 0, 'thought_tokens': 0, 'total_tokens': 0}

    try:
        for raw_line in resp.iter_lines(decode_unicode=True):
            if should_stop and should_stop():
                break
            if not raw_line:
                continue
            line = raw_line.strip()
            if not line.startswith('data:'):
                continue
            data_str = line[5:].strip()
            if data_str == '[DONE]':
                break
            try:
                chunk = json.loads(data_str)
            except Exception:
                continue

            if chunk.get('usage'):
                u = chunk['usage']
                in_tok = int(u.get('prompt_tokens') or 0)
                out_tok = int(u.get('completion_tokens') or 0)
                tot_tok = int(u.get('total_tokens') or (in_tok + out_tok))
                usage = {
                    'prompt_tokens': in_tok,
                    'completion_tokens': out_tok,
                    'thought_tokens': 0,
                    'total_tokens': tot_tok,
                }
                yield {'type': 'usage', 'usage': usage, 'interaction_id': None}

            choices = chunk.get('choices') or []
            if not choices:
                continue
            delta = choices[0].get('delta') or {}
            reasoning = delta.get('reasoning_content') or delta.get('reasoning') or ''
            if reasoning:
                thought_chunks.append(reasoning)
                yield {'type': 'thought', 'text': reasoning}
            content_piece = delta.get('content') or ''
            if content_piece:
                text_chunks.append(content_piece)
                yield {'type': 'token', 'text': content_piece}

            for tc_delta in delta.get('tool_calls') or []:
                idx = tc_delta.get('index', 0)
                entry = tc_by_index.setdefault(idx, {
                    'id': tc_delta.get('id') or f"call_{idx}",
                    'type': 'function',
                    'function': {'name': '', 'arguments': ''},
                })
                if tc_delta.get('id'):
                    entry['id'] = tc_delta['id']
                fn_d = tc_delta.get('function') or {}
                if fn_d.get('name'):
                    entry['function']['name'] += fn_d['name']
                if fn_d.get('arguments'):
                    entry['function']['arguments'] += fn_d['arguments']
    finally:
        resp.close()

    tool_calls = [tc_by_index[idx] for idx in sorted(tc_by_index)]
    for tc in tool_calls:
        yield {'type': 'tool_call', 'tool_call': tc}

    yield {
        'type': 'done',
        'content': ''.join(text_chunks),
        'thought': ''.join(thought_chunks),
        'tool_calls': tool_calls,
        'citations': [],
        'usage': usage,
        'interaction_id': None,
    }


class LLMProvider(models.Model):
    _name = 'llm.provider'
    _description = 'LLM & AI Gateway Provider'
    _order = 'sequence, name'

    name = fields.Char(string="Provider Name", required=True)
    sequence = fields.Integer(string="Sequence", default=10)
    provider_type = fields.Selection([
        ('hermes', 'Hermes REST Gateway'),
        ('openai', 'OpenAI'),
        ('anthropic', 'Anthropic Claude'),
        ('ollama', 'Ollama (Local / Remote)'),
        ('generic_openai', 'OpenAI-Compatible (vLLM / Groq / DeepSeek / TGI)'),
    ], string="Provider Type", default='hermes', required=True)

    api_base = fields.Char(
        string="API Base URL",
        default="http://localhost:8000/v1",
        help="Base URL of the API. E.g. https://api.openai.com/v1 or http://localhost:11434/v1"
    )
    api_key = fields.Char(string="API Key / Secret Token")
    chat_model = fields.Char(
        string="Chat Model",
        default="hermes-3-llama-3.1-8b",
        help="Model ID used for reasoning and completions (e.g. hermes-3-llama-3.1-8b, gpt-4o, claude-3-5-sonnet)."
    )
    embedding_model = fields.Char(
        string="Embedding Model",
        default="text-embedding-3-small",
        help="Model ID used for vector embeddings."
    )
    embedding_dimension = fields.Integer(
        string="Embedding Dimension",
        default=1536,
        help="Dimension of vector embeddings (standard is 1536 for OpenAI / pgvector)."
    )
    temperature = fields.Float(string="Temperature", default=0.7)
    max_tokens = fields.Integer(string="Max Response Tokens", default=4096)
    timeout = fields.Integer(string="Timeout (seconds)", default=90)
    company_id = fields.Many2one(
        'res.company',
        string="Company",
        index=True,
        help="Optional company scope for this provider and its fallback API key.",
    )
    encrypted_api_key = fields.Char(
        string="Encrypted Fallback API Key",
        copy=False,
        groups='base.group_system',
    )
    fallback_api_key_input = fields.Char(
        string="Company Fallback API Key",
        compute='_compute_fallback_api_key_input',
        inverse='_inverse_fallback_api_key_input',
        help="Optional Fernet-encrypted company/system fallback key used when a user has no personal BYOK key.",
    )
    fallback_key_masked = fields.Char(string="Fallback Key Preview", readonly=True, copy=False)
    allow_company_fallback = fields.Boolean(
        string="Allow Company Fallback Key",
        default=True,
        help="If enabled, users without a personal BYOK key fall back to this provider's key.",
    )
    headers_json = fields.Text(
        string="Custom Headers (JSON)",
        help="Optional custom HTTP headers to pass with every request in JSON format."
    )
    active = fields.Boolean(default=True)

    def _compute_fallback_api_key_input(self):
        for rec in self:
            rec.fallback_api_key_input = ''

    def _inverse_fallback_api_key_input(self):
        for rec in self:
            raw = (rec.fallback_api_key_input or '').strip()
            if raw:
                rec.sudo().write({
                    'encrypted_api_key': crypto_utils.encrypt_secret(self.env, raw),
                    'fallback_key_masked': crypto_utils.mask_secret(raw),
                    'api_key': '',
                })

    def _get_request_headers(self, api_key=None):
        self.ensure_one()
        headers = {
            'Content-Type': 'application/json',
            'Accept': 'application/json',
        }
        token = api_key if api_key is not None else self.resolve_api_key(user=self.env.user, allow_empty=True)
        if token:
            if self.provider_type == 'anthropic':
                headers['x-api-key'] = token
                headers['anthropic-version'] = '2023-06-01'
            else:
                headers['Authorization'] = f"Bearer {token}"

        if self.headers_json:
            try:
                custom = json.loads(self.headers_json)
                if isinstance(custom, dict):
                    headers.update(custom)
            except Exception as e:
                _logger.warning("Could not parse custom headers_json: %s", e)
        return headers

    def resolve_api_key(self, user=None, allow_empty=False):
        """
        Resolve API key in precedence order:
        1. Active per-user BYOK key (ai.user.api.key) matching provider_type
        2. Provider's encrypted company fallback key (if allow_company_fallback)
        3. Legacy plaintext provider.api_key field (if allow_company_fallback)
        """
        self.ensure_one()
        target_user = user or self.env.user
        if target_user:
            user_key = self.env['ai.user.api.key'].sudo().search([
                ('user_id', '=', target_user.id),
                ('provider_type', '=', self.provider_type),
                ('active', '=', True),
                '|', ('company_id', '=', target_user.company_id.id), ('company_id', '=', False),
            ], order='company_id desc, id desc', limit=1)
            if user_key:
                decrypted = user_key.get_decrypted_key()
                if decrypted:
                    return decrypted

        if self.allow_company_fallback:
            if self.sudo().encrypted_api_key:
                decrypted = crypto_utils.decrypt_secret(self.env, self.sudo().encrypted_api_key)
                if decrypted:
                    return decrypted
            if self.sudo().api_key:
                return self.sudo().api_key

        if allow_empty:
            return ""
        # Local Ollama does not strictly require a real key
        if self.provider_type == 'ollama' and ('localhost' in (self.api_base or '') or '127.0.0.1' in (self.api_base or '')):
            return "ollama"

        raise UserError(_(
            "No API key configured for provider '%s' (%s). Add your personal BYOK key in "
            "AI Workspace → Settings → API Keys, or ask an administrator to configure a company fallback key."
        ) % (self.name, self.provider_type))

    def test_provider_key(self, raw_key):
        """Verify an explicit key against this provider."""
        self.ensure_one()
        test_messages = [{"role": "user", "content": "Reply with OK."}]
        res = self.with_context(explicit_api_key=raw_key).chat_completion(test_messages, max_tokens=16)
        return {'ok': True, 'model': self.chat_model, 'reply': res.get('content', 'OK')}

    def chat_completion(self, messages, tools=None, tool_choice='auto', **kwargs):
        """
        Execute chat completion with tool calling support.
        """
        self.ensure_one()
        if self.provider_type == 'anthropic':
            return self._anthropic_chat_completion(messages, tools=tools, **kwargs)
        else:
            return self._openai_compatible_chat_completion(messages, tools=tools, tool_choice=tool_choice, **kwargs)

    def chat_completion_stream(self, messages, tools=None, attachments=None, **kwargs):
        """
        Streaming completion generator yielding normalized event dicts:
        - {'type': 'thought', 'text': str}
        - {'type': 'token', 'text': str}
        - {'type': 'tool_call', 'tool_call': {'id': ..., 'type': 'function', 'function': {'name': ..., 'arguments': ...}}}
        - {'type': 'citation', 'citation': {'title': ..., 'url': ...}}
        - {'type': 'usage', 'usage': {'prompt_tokens': int, 'completion_tokens': int, 'total_tokens': int}, 'interaction_id': str|None}
        - {'type': 'done', 'content': str, 'tool_calls': list, 'citations': list, 'thought': str, 'interaction_id': str|None}
        """
        self.ensure_one()
        if self.provider_type in ('hermes', 'openai', 'ollama', 'generic_openai'):
            yield from self._openai_compatible_chat_completion_stream(messages, tools=tools, **kwargs)
            return

        res = self.chat_completion(messages, tools=tools, **kwargs)
        content = res.get('content') or ""
        if content:
            yield {'type': 'token', 'text': content}
        for tc in res.get('tool_calls') or []:
            yield {'type': 'tool_call', 'tool_call': tc}
        if res.get('usage'):
            yield {'type': 'usage', 'usage': res['usage'], 'interaction_id': None}
        yield {
            'type': 'done',
            'content': content,
            'tool_calls': res.get('tool_calls') or [],
            'citations': [],
            'thought': '',
            'interaction_id': None,
        }

    def _build_openai_payload(self, messages, tools=None, tool_choice='auto', stream=False, include_usage=False, **kwargs):
        self.ensure_one()
        payload = {
            "model": kwargs.get('model_override') or self.chat_model or "hermes-3-llama-3.1-8b",
            "messages": messages,
            "temperature": kwargs.get('temperature', self.temperature),
            "max_tokens": kwargs.get('max_tokens', self.max_tokens),
        }
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = tool_choice
        if stream:
            payload["stream"] = True
            if include_usage:
                payload["stream_options"] = {"include_usage": True}
        return payload

    def _prepare_openai_stream_request(self, messages, tools=None, tool_choice='auto', **kwargs):
        """Prepare stateless HTTP request parameters for OpenAI-compatible SSE streaming."""
        self.ensure_one()
        base_url = (self.api_base or "").rstrip('/')
        endpoint = f"{base_url}/chat/completions" if not base_url.endswith('/chat/completions') else base_url
        api_key = kwargs.get('api_key') or self.env.context.get('explicit_api_key') or self.resolve_api_key(
            user=kwargs.get('human_user') or self.env.user,
            allow_empty=True,
        )
        headers = self._get_request_headers(api_key=api_key)
        headers['Accept'] = 'text/event-stream'
        payload = self._build_openai_payload(
            messages=messages,
            tools=tools,
            tool_choice=tool_choice,
            stream=True,
            include_usage=True,
            **kwargs,
        )
        return {
            'endpoint': endpoint,
            'headers': headers,
            'payload': payload,
            'timeout': self.timeout or 60,
            'provider_name': self.name,
        }

    @api.model
    def _iter_openai_sse_response(self, req_cfg, should_stop=None):
        """Stream OpenAI-compatible /chat/completions SSE with zero ORM/cursor dependencies."""
        yield from iter_openai_sse_stream(req_cfg, should_stop=should_stop)

    def _openai_compatible_chat_completion_stream(self, messages, tools=None, tool_choice='auto', **kwargs):
        """Stream OpenAI-compatible /chat/completions SSE (supports Ollama Cloud, OpenAI, OpenRouter, vLLM)."""
        req_cfg = self._prepare_openai_stream_request(messages, tools=tools, tool_choice=tool_choice, **kwargs)
        yield from iter_openai_sse_stream(req_cfg, should_stop=kwargs.get('should_stop'))

    def _openai_compatible_chat_completion(self, messages, tools=None, tool_choice='auto', **kwargs):
        base_url = (self.api_base or "").rstrip('/')
        endpoint = f"{base_url}/chat/completions" if not base_url.endswith('/chat/completions') else base_url
        api_key = kwargs.get('api_key') or self.env.context.get('explicit_api_key') or self.resolve_api_key(
            user=kwargs.get('human_user') or self.env.user,
            allow_empty=True,
        )
        headers = self._get_request_headers(api_key=api_key)

        payload = self._build_openai_payload(
            messages=messages,
            tools=tools,
            tool_choice=tool_choice,
            stream=False,
            **kwargs,
        )

        try:
            response = requests.post(endpoint, headers=headers, json=payload, timeout=self.timeout)
            response.raise_for_status()
            res_json = response.json()
        except requests.exceptions.RequestException as e:
            err_msg = f"LLM Provider [{self.name}] request failed: {str(e)}"
            if hasattr(e, 'response') and e.response is not None:
                err_msg += f" - Response: {e.response.text}"
            _logger.error(err_msg)
            raise UserError(err_msg)

        choices = res_json.get('choices', [])
        if not choices:
            raise UserError(_("LLM returned an empty choice list."))

        choice = choices[0]
        message = choice.get('message', {})
        usage = res_json.get('usage', {})

        return {
            'role': message.get('role', 'assistant'),
            'content': message.get('content') or "",
            'tool_calls': message.get('tool_calls') or [],
            'finish_reason': choice.get('finish_reason'),
            'usage': {
                'prompt_tokens': usage.get('prompt_tokens', 0),
                'completion_tokens': usage.get('completion_tokens', 0),
                'total_tokens': usage.get('total_tokens', 0),
            }
        }

    def _anthropic_chat_completion(self, messages, tools=None, **kwargs):
        base_url = (self.api_base or "https://api.anthropic.com/v1").rstrip('/')
        endpoint = f"{base_url}/messages" if not base_url.endswith('/messages') else base_url
        headers = self._get_request_headers()

        system_prompt = ""
        anthropic_messages = []
        for msg in messages:
            if msg.get('role') == 'system':
                system_prompt += (msg.get('content', '') + "\n\n")
            else:
                anthropic_messages.append({
                    'role': msg.get('role'),
                    'content': msg.get('content') or "",
                })

        payload = {
            "model": self.chat_model or "claude-3-5-sonnet-20241022",
            "messages": anthropic_messages,
            "max_tokens": kwargs.get('max_tokens', self.max_tokens),
            "temperature": kwargs.get('temperature', self.temperature),
        }
        if system_prompt:
            payload["system"] = system_prompt.strip()

        if tools:
            anthropic_tools = []
            for t in tools:
                if t.get('type') == 'function':
                    fn = t.get('function', {})
                    anthropic_tools.append({
                        "name": fn.get('name'),
                        "description": fn.get('description', ''),
                        "input_schema": fn.get('parameters', {"type": "object", "properties": {}})
                    })
            if anthropic_tools:
                payload["tools"] = anthropic_tools

        try:
            response = requests.post(endpoint, headers=headers, json=payload, timeout=self.timeout)
            response.raise_for_status()
            res_json = response.json()
        except requests.exceptions.RequestException as e:
            err_msg = f"Anthropic Provider [{self.name}] request failed: {str(e)}"
            if hasattr(e, 'response') and e.response is not None:
                err_msg += f" - Response: {e.response.text}"
            _logger.error(err_msg)
            raise UserError(err_msg)

        content_blocks = res_json.get('content', [])
        final_text = ""
        tool_calls = []

        for block in content_blocks:
            if block.get('type') == 'text':
                final_text += block.get('text', '')
            elif block.get('type') == 'tool_use':
                tool_calls.append({
                    'id': block.get('id'),
                    'type': 'function',
                    'function': {
                        'name': block.get('name'),
                        'arguments': json.dumps(block.get('input', {})),
                    }
                })

        usage = res_json.get('usage', {})
        prompt_tokens = usage.get('input_tokens', 0)
        completion_tokens = usage.get('output_tokens', 0)

        return {
            'role': 'assistant',
            'content': final_text,
            'tool_calls': tool_calls,
            'finish_reason': res_json.get('stop_reason'),
            'usage': {
                'prompt_tokens': prompt_tokens,
                'completion_tokens': completion_tokens,
                'total_tokens': prompt_tokens + completion_tokens,
            }
        }

    def generate_embedding(self, text):
        """
        Generate embedding vector for text using provider.
        """
        self.ensure_one()
        base_url = (self.api_base or "https://api.openai.com/v1").rstrip('/')
        endpoint = f"{base_url}/embeddings" if not base_url.endswith('/embeddings') else base_url
        headers = self._get_request_headers()

        payload = {
            "model": self.embedding_model or "text-embedding-3-small",
            "input": text,
        }

        try:
            response = requests.post(endpoint, headers=headers, json=payload, timeout=self.timeout)
            response.raise_for_status()
            res_json = response.json()
            data = res_json.get('data', [])
            if data and 'embedding' in data[0]:
                return data[0]['embedding']
            raise UserError(_("No embedding returned in provider response."))
        except Exception as e:
            _logger.error("Embedding generation failed on provider [%s]: %s", self.name, e)
            raise UserError(_("Failed to generate embedding: %s") % str(e))

    def action_test_connection(self):
        """
        Test provider connectivity.
        """
        self.ensure_one()
        test_messages = [{"role": "user", "content": "Respond with 'Provider Online' if you can read this."}]
        try:
            result = self.chat_completion(test_messages, max_tokens=20)
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _("Provider Connection Successful"),
                    'message': _("Response from %s: %s") % (self.name, result.get('content', '')),
                    'type': 'success',
                    'sticky': False,
                }
            }
        except Exception as e:
            raise UserError(_("Connection test failed: %s") % str(e))
