# -*- coding: utf-8 -*-
import json
import logging
import re
import requests
from odoo import api, fields, models, _
from odoo.exceptions import UserError
from . import crypto_utils

_logger = logging.getLogger(__name__)


class AIMCPServer(models.Model):
    _name = 'ai.mcp.server'
    _description = 'Remote Model Context Protocol (MCP) Server'
    _order = 'name, id'

    name = fields.Char(string="Server Name", required=True)
    url = fields.Char(
        string="Endpoint URL",
        required=True,
        help="Remote MCP HTTP endpoint (e.g. https://mcp.example.com/mcp).",
    )
    transport = fields.Selection([
        ('streamable_http', 'Streamable HTTP (JSON-RPC 2.0)'),
        ('sse', 'HTTP + SSE'),
    ], string="Transport", default='streamable_http', required=True)

    encrypted_auth_token = fields.Char(
        string="Encrypted Bearer Token",
        copy=False,
        groups='base.group_system',
    )
    auth_token_input = fields.Char(
        string="Bearer Token",
        compute='_compute_auth_token_input',
        inverse='_inverse_auth_token_input',
        help="Write-only Bearer token stored Fernet-encrypted at rest.",
    )
    token_masked = fields.Char(string="Token Preview", readonly=True, copy=False)
    headers_json = fields.Text(string="Extra Headers (JSON)")
    timeout = fields.Integer(string="Timeout (seconds)", default=30)
    default_approval_required = fields.Boolean(
        string="Require Approval for Synced Tools",
        default=True,
        help="Default Needs You approval gate applied to newly synced MCP tools.",
    )
    last_synced_at = fields.Datetime(string="Last Synced", readonly=True)
    active = fields.Boolean(default=True)

    skill_ids = fields.One2many('ai.skill', 'mcp_server_id', string="Synced MCP Tools")
    tool_count = fields.Integer(string="Tools", compute='_compute_tool_count')

    @api.depends('skill_ids')
    def _compute_tool_count(self):
        for rec in self:
            rec.tool_count = len(rec.skill_ids)

    def _compute_auth_token_input(self):
        for rec in self:
            rec.auth_token_input = ''

    def _inverse_auth_token_input(self):
        for rec in self:
            raw = (rec.auth_token_input or '').strip()
            if raw:
                rec.sudo().write({
                    'encrypted_auth_token': crypto_utils.encrypt_secret(self.env, raw),
                    'token_masked': crypto_utils.mask_secret(raw),
                })

    def _get_headers(self):
        self.ensure_one()
        headers = {
            'Content-Type': 'application/json',
            'Accept': 'application/json, text/event-stream',
        }
        if self.sudo().encrypted_auth_token:
            tok = crypto_utils.decrypt_secret(self.env, self.sudo().encrypted_auth_token)
            if tok:
                headers['Authorization'] = f"Bearer {tok}"
        if self.headers_json:
            try:
                extra = json.loads(self.headers_json)
                if isinstance(extra, dict):
                    headers.update(extra)
            except Exception:
                pass
        return headers

    def _mcp_rpc_call(self, method, params=None, req_id=1):
        """Execute a JSON-RPC 2.0 call against the remote MCP endpoint."""
        self.ensure_one()
        if not self.url:
            raise UserError(_("MCP server URL is not configured."))
        payload = {
            'jsonrpc': '2.0',
            'id': req_id,
            'method': method,
            'params': params or {},
        }
        try:
            resp = requests.post(
                self.url.strip(),
                headers=self._get_headers(),
                json=payload,
                timeout=self.timeout or 30,
            )
            resp.raise_for_status()
        except requests.exceptions.RequestException as exc:
            raise UserError(_("MCP request to %s failed: %s") % (self.name, exc))

        content_type = (resp.headers.get('Content-Type') or '').lower()
        body = None
        if 'text/event-stream' in content_type or resp.text.lstrip().startswith('event:') or resp.text.lstrip().startswith('data:'):
            for line in resp.text.splitlines():
                line = line.strip()
                if line.startswith('data:'):
                    data_str = line[5:].strip()
                    if data_str and data_str != '[DONE]':
                        try:
                            candidate = json.loads(data_str)
                            if isinstance(candidate, dict) and ('result' in candidate or 'error' in candidate):
                                body = candidate
                        except Exception:
                            continue
        else:
            try:
                body = resp.json()
            except Exception as exc:
                raise UserError(_("Invalid JSON returned by MCP server %s: %s") % (self.name, exc))

        if not isinstance(body, dict):
            raise UserError(_("Unexpected response from MCP server %s.") % self.name)
        if 'error' in body and body['error']:
            err = body['error']
            msg = err.get('message') if isinstance(err, dict) else str(err)
            raise UserError(_("MCP error from %s: %s") % (self.name, msg))
        return body.get('result') or {}

    def action_sync_tools(self):
        """Discover remote tools via MCP tools/list and sync into ai.skill records."""
        total_synced = 0
        for server in self:
            try:
                server._mcp_rpc_call('initialize', {
                    'protocolVersion': '2025-03-26',
                    'capabilities': {},
                    'clientInfo': {'name': 'ansis_ai_odoo', 'version': '18.0.1'},
                }, req_id=1)
            except Exception:
                # Some stateless MCP endpoints do not require initialize
                pass

            result = server._mcp_rpc_call('tools/list', {}, req_id=2)
            tools = result.get('tools') or []
            skill_model = self.env['ai.skill']
            for tool in tools:
                raw_name = tool.get('name')
                if not raw_name:
                    continue
                safe_slug = re.sub(r'[^a-zA-Z0-9_]+', '_', raw_name).strip('_').lower()
                code = f"mcp_{server.id}_{safe_slug}"[:64]
                schema = tool.get('inputSchema') or tool.get('input_schema') or {
                    'type': 'object', 'properties': {}, 'required': [],
                }
                vals = {
                    'name': f"[{server.name}] {raw_name}",
                    'code': code,
                    'category': 'custom',
                    'skill_type': 'mcp_tool',
                    'mcp_server_id': server.id,
                    'mcp_tool_name': raw_name,
                    'description': tool.get('description') or f"MCP tool {raw_name} from {server.name}",
                    'input_schema': json.dumps(schema, indent=2),
                    'active': True,
                }
                existing = skill_model.search([
                    ('mcp_server_id', '=', server.id),
                    ('mcp_tool_name', '=', raw_name),
                ], limit=1)
                if existing:
                    existing.write(vals)
                else:
                    vals['approval_required'] = server.default_approval_required
                    skill_model.create(vals)
                total_synced += 1

            server.write({'last_synced_at': fields.Datetime.now()})

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _("MCP Tools Synced"),
                'message': _("Synchronized %s tool(s) from MCP server(s).") % total_synced,
                'type': 'success',
                'sticky': False,
            },
        }

    def call_tool(self, tool_name, arguments=None):
        """Invoke a remote MCP tool via tools/call."""
        self.ensure_one()
        if not self.active:
            raise UserError(_("MCP server '%s' is archived.") % self.name)
        result = self._mcp_rpc_call('tools/call', {
            'name': tool_name,
            'arguments': arguments or {},
        }, req_id=3)
        return result
