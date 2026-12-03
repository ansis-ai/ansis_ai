# -*- coding: utf-8 -*-
import json
import logging
import requests
from odoo import models, fields, api, _
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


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
    headers_json = fields.Text(
        string="Custom Headers (JSON)",
        help="Optional custom HTTP headers to pass with every request in JSON format."
    )
    active = fields.Boolean(default=True)

    def _get_request_headers(self):
        self.ensure_one()
        headers = {
            'Content-Type': 'application/json',
            'Accept': 'application/json',
        }
        if self.api_key:
            if self.provider_type == 'anthropic':
                headers['x-api-key'] = self.api_key
                headers['anthropic-version'] = '2023-06-01'
            else:
                headers['Authorization'] = f"Bearer {self.api_key}"

        if self.headers_json:
            try:
                custom = json.loads(self.headers_json)
                if isinstance(custom, dict):
                    headers.update(custom)
            except Exception as e:
                _logger.warning("Could not parse custom headers_json: %s", e)
        return headers

    def chat_completion(self, messages, tools=None, tool_choice='auto', **kwargs):
        """
        Execute chat completion with tool calling support.
        """
        self.ensure_one()
        if self.provider_type == 'anthropic':
            return self._anthropic_chat_completion(messages, tools=tools, **kwargs)
        else:
            return self._openai_compatible_chat_completion(messages, tools=tools, tool_choice=tool_choice, **kwargs)

    def _openai_compatible_chat_completion(self, messages, tools=None, tool_choice='auto', **kwargs):
        base_url = (self.api_base or "").rstrip('/')
        endpoint = f"{base_url}/chat/completions" if not base_url.endswith('/chat/completions') else base_url
        headers = self._get_request_headers()

        payload = {
            "model": self.chat_model or "hermes-3-llama-3.1-8b",
            "messages": messages,
            "temperature": kwargs.get('temperature', self.temperature),
            "max_tokens": kwargs.get('max_tokens', self.max_tokens),
        }
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = tool_choice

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
