# -*- coding: utf-8 -*-
import logging
from cryptography.fernet import Fernet, InvalidToken

_logger = logging.getLogger(__name__)

PARAM_KEY = 'ansis_ai.encryption_key'
LEGACY_PARAM_KEY = 'ansis_ai_gemini.encryption_key'


def _get_or_create_fernet(env):
    """Return a Fernet instance backed by ir.config_parameter master secret."""
    icp = env['ir.config_parameter'].sudo()
    secret = icp.get_param(PARAM_KEY) or icp.get_param(LEGACY_PARAM_KEY)
    if not secret:
        secret = Fernet.generate_key().decode('ascii')
        icp.set_param(PARAM_KEY, secret)
    return Fernet(secret.encode('ascii'))


def encrypt_secret(env, plaintext):
    """Encrypt a plaintext API key or token using Fernet."""
    if not plaintext:
        return ''
    f = _get_or_create_fernet(env)
    return f.encrypt(plaintext.strip().encode('utf-8')).decode('ascii')


def decrypt_secret(env, token):
    """Decrypt a Fernet-encrypted API key or token. Returns '' if empty or invalid."""
    if not token:
        return ''
    f = _get_or_create_fernet(env)
    try:
        return f.decrypt(token.encode('ascii')).decode('utf-8')
    except InvalidToken:
        _logger.warning("Failed to decrypt stored AI secret (invalid encryption token).")
        return ''


def mask_secret(plaintext):
    """Return a safe masked preview (e.g. 'AIza••••1234') without exposing the secret."""
    if not plaintext:
        return ''
    clean = plaintext.strip()
    if len(clean) <= 8:
        return '•' * len(clean)
    return f"{clean[:4]}••••{clean[-4:]}"
