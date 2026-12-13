# -*- coding: utf-8 -*-
import logging
from odoo import api, fields, models, _
from odoo.exceptions import UserError
from . import crypto_utils

_logger = logging.getLogger(__name__)


class AIUserAPIKey(models.Model):
    _name = 'ai.user.api.key'
    _description = 'Per-User BYOK AI API Key'
    _order = 'id desc'

    name = fields.Char(string="Label", default="My AI API Key", required=True)
    user_id = fields.Many2one(
        'res.users',
        string="Owner",
        required=True,
        ondelete='cascade',
        index=True,
        default=lambda self: self.env.user,
    )
    company_id = fields.Many2one(
        'res.company',
        string="Company",
        default=lambda self: self.env.company,
        index=True,
    )
    provider_type = fields.Selection([
        ('gemini', 'Google Gemini'),
        ('ollama', 'Ollama Cloud / Local'),
        ('openai', 'OpenAI'),
        ('anthropic', 'Anthropic Claude'),
        ('generic_openai', 'OpenAI-Compatible'),
        ('hermes', 'Hermes Gateway'),
    ], string="Provider", default='gemini', required=True, index=True)

    encrypted_key = fields.Char(
        string="Encrypted API Key",
        copy=False,
        groups='base.group_system',
    )
    api_key_input = fields.Char(
        string="API Key",
        compute='_compute_api_key_input',
        inverse='_inverse_api_key_input',
        help="Write-only field. Stored Fernet-encrypted and never returned in plaintext.",
    )
    key_masked = fields.Char(string="Key Preview", readonly=True, copy=False)
    active = fields.Boolean(default=True)
    last_tested_at = fields.Datetime(string="Last Tested", readonly=True)
    last_test_status = fields.Selection([
        ('untested', 'Untested'),
        ('ok', 'Verified'),
        ('error', 'Failed'),
    ], string="Status", default='untested', readonly=True)

    _sql_constraints = [
        (
            'user_provider_company_unique',
            'unique(user_id, provider_type, company_id)',
            'Only one API key per user, provider, and company is allowed.',
        ),
    ]

    def _compute_api_key_input(self):
        for rec in self:
            rec.api_key_input = ''

    def _inverse_api_key_input(self):
        for rec in self:
            raw = (rec.api_key_input or '').strip()
            if raw:
                rec.sudo().write({
                    'encrypted_key': crypto_utils.encrypt_secret(self.env, raw),
                    'key_masked': crypto_utils.mask_secret(raw),
                    'last_test_status': 'untested',
                })

    def get_decrypted_key(self):
        """Internal server-side decryption helper. Never expose via controllers."""
        self.ensure_one()
        return crypto_utils.decrypt_secret(self.env, self.sudo().encrypted_key)

    @api.model
    def set_user_key(self, raw_key, user=None, label=None, provider_type='gemini'):
        target_user = user or self.env.user
        clean = (raw_key or '').strip()
        if not clean:
            raise UserError(_("API key cannot be empty."))
        encrypted = crypto_utils.encrypt_secret(self.env, clean)
        masked = crypto_utils.mask_secret(clean)
        existing = self.sudo().search([
            ('user_id', '=', target_user.id),
            ('provider_type', '=', provider_type),
            ('company_id', '=', target_user.company_id.id),
        ], limit=1)
        vals = {
            'encrypted_key': encrypted,
            'key_masked': masked,
            'active': True,
            'last_test_status': 'untested',
        }
        if label:
            vals['name'] = label
        if existing:
            existing.sudo().write(vals)
            return existing
        vals.update({
            'name': label or _("My %s API Key") % provider_type.capitalize(),
            'user_id': target_user.id,
            'company_id': target_user.company_id.id,
            'provider_type': provider_type,
        })
        return self.sudo().create(vals)

    @api.model
    def clear_user_key(self, user=None, provider_type='gemini'):
        target_user = user or self.env.user
        recs = self.sudo().search([
            ('user_id', '=', target_user.id),
            ('provider_type', '=', provider_type),
        ])
        if recs:
            recs.unlink()
        return True

    def action_test_key(self):
        self.ensure_one()
        raw_key = self.get_decrypted_key()
        if not raw_key:
            raise UserError(_("No encrypted API key is stored on this record."))
        provider = self.env['llm.provider'].sudo().search([
            ('provider_type', '=', self.provider_type),
        ], order='sequence asc, id asc', limit=1)
        if not provider:
            raise UserError(_("No LLM Provider record of type '%s' exists to test against.") % self.provider_type)
        try:
            res = provider.test_provider_key(raw_key)
            self.sudo().write({
                'last_tested_at': fields.Datetime.now(),
                'last_test_status': 'ok',
            })
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _("API Key Verified"),
                    'message': _("Connected successfully (%s).") % (res.get('model') or provider.chat_model),
                    'type': 'success',
                    'sticky': False,
                },
            }
        except Exception as e:
            self.sudo().write({
                'last_tested_at': fields.Datetime.now(),
                'last_test_status': 'error',
            })
            raise UserError(_("Key verification failed: %s") % str(e))
