# -*- coding: utf-8 -*-
import json
import logging
from pydantic import Field
from google.adk.models.google_llm import Gemini
from google.adk.models.lite_llm import LiteLlm

_logger = logging.getLogger(__name__)

_DEFAULT_LOCAL_OLLAMA_BASE = 'http://localhost:11434/v1'
_LEGACY_PROVIDER_DEFAULT_BASE = 'http://localhost:8000/v1'


class OdooByokGemini(Gemini):
    """
    Google ADK Gemini wrapper scoped strictly to a per-user/per-provider BYOK key.

    Passes ``client_kwargs={'api_key': ...}`` so ADK's per-loop cached ``genai.Client``
    uses the user's decrypted key without ever mutating ``os.environ``.
    """

    odoo_api_key: str = Field(default='', exclude=True, repr=False)

    def __init__(self, model: str = 'gemini-4-hydrogen', odoo_api_key: str = '', **kwargs):
        init_kwargs = dict(kwargs)
        if odoo_api_key:
            ck = dict(init_kwargs.get('client_kwargs') or {})
            ck.setdefault('api_key', odoo_api_key)
            init_kwargs['client_kwargs'] = ck
        super().__init__(model=model, odoo_api_key=odoo_api_key or '', **init_kwargs)


def _normalize_api_base(api_base):
    base = (api_base or '').strip().rstrip('/')
    if base.endswith('/chat/completions'):
        base = base[:-len('/chat/completions')].rstrip('/')
    elif base.endswith('/completions'):
        base = base[:-len('/completions')].rstrip('/')
    return base


def _parse_extra_headers(headers_json):
    if not headers_json:
        return None
    try:
        parsed = json.loads(headers_json)
        if isinstance(parsed, dict) and parsed:
            return {str(k): str(v) for k, v in parsed.items()}
    except Exception:
        _logger.debug("Ignoring malformed provider headers_json in ADK factory.")
    return None


def strip_litellm_prefix(model_name):
    """Return canonical model ID without LiteLLM provider routing prefix for usage/pricing lookup."""
    raw = (model_name or '').strip()
    for prefix in ('openai/', 'ollama_chat/', 'ollama/', 'anthropic/', 'gemini/'):
        if raw.startswith(prefix):
            return raw[len(prefix):]
    return raw


def build_adk_model(
    provider_type,
    chat_model='',
    api_key='',
    api_base='',
    headers_json='',
    model_override='',
):
    """
    Construct an isolated ADK BaseLlm instance for any configured ``llm.provider``.

    - ``gemini`` -> ``OdooByokGemini`` using per-user/fallback ``genai.Client``
    - ``ollama`` -> ``LiteLlm`` routing Ollama Cloud (``https://ollama.com/v1``) or local ``/v1`` via ``openai/<model>``
    - ``openai`` / ``anthropic`` / ``generic_openai`` / ``hermes`` -> ``LiteLlm``
    """
    ptype = (provider_type or 'gemini').strip().lower()
    effective_model = (model_override or chat_model or '').strip()
    extra_headers = _parse_extra_headers(headers_json)

    if ptype == 'gemini':
        gemini_model = strip_litellm_prefix(effective_model) or 'gemini-4-hydrogen'
        return OdooByokGemini(
            model=gemini_model,
            odoo_api_key=(api_key or '').strip(),
        )

    base = _normalize_api_base(api_base)

    if ptype == 'ollama':
        ollama_model = effective_model or 'gemma4:31b'
        if not base or base == _LEGACY_PROVIDER_DEFAULT_BASE:
            base = _DEFAULT_LOCAL_OLLAMA_BASE
        if base.endswith('/v1'):
            route_model = ollama_model if ollama_model.startswith('openai/') else f"openai/{ollama_model}"
        else:
            route_model = ollama_model if ollama_model.startswith('ollama_chat/') else f"ollama_chat/{ollama_model}"
        kwargs = {
            'api_base': base,
            'api_key': (api_key or '').strip() or 'ollama',
        }
        if extra_headers:
            kwargs['extra_headers'] = extra_headers
        return LiteLlm(model=route_model, **kwargs)

    if ptype == 'openai':
        openai_model = effective_model or 'gpt-4o-mini'
        route_model = openai_model if '/' in openai_model else f"openai/{openai_model}"
        kwargs = {}
        if api_key:
            kwargs['api_key'] = api_key.strip()
        if base and base != _LEGACY_PROVIDER_DEFAULT_BASE:
            kwargs['api_base'] = base
        if extra_headers:
            kwargs['extra_headers'] = extra_headers
        return LiteLlm(model=route_model, **kwargs)

    if ptype == 'anthropic':
        anth_model = effective_model or 'claude-sonnet-4-20250514'
        route_model = anth_model if '/' in anth_model else f"anthropic/{anth_model}"
        kwargs = {}
        if api_key:
            kwargs['api_key'] = api_key.strip()
        if base and base != _LEGACY_PROVIDER_DEFAULT_BASE and 'api.openai.com' not in base:
            kwargs['api_base'] = base
        if extra_headers:
            kwargs['extra_headers'] = extra_headers
        return LiteLlm(model=route_model, **kwargs)

    # generic_openai / hermes / OpenAI-compatible gateways
    compat_model = effective_model or 'hermes-3-llama-3.1-8b'
    route_model = compat_model if compat_model.startswith('openai/') else f"openai/{compat_model}"
    kwargs = {
        'api_key': (api_key or '').strip() or 'dummy',
    }
    if base:
        kwargs['api_base'] = base
    if extra_headers:
        kwargs['extra_headers'] = extra_headers
    return LiteLlm(model=route_model, **kwargs)
