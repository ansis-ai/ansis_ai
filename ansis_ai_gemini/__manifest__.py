# -*- coding: utf-8 -*-
{
    'name': 'Ansis AI: Google Gemini Engine (Interactions API & BYOK)',
    'version': '18.0.1.0.0',
    'category': 'Productivity/Artificial Intelligence',
    'summary': 'Google Gemini Interactions API provider with per-user Fernet BYOK keys, streaming thoughts, multimodal attachments, Google Search grounding, and embeddings.',
    'description': """
Ansis AI: Google Gemini Engine
==============================
Extends ``ansis_ai_base`` with native Google Gemini support using the official
``google-genai`` SDK (>= 3.8.0) and the Interactions API:

* **Per-User BYOK Vault (``ai.user.api.key``)**: Fernet-encrypted API keys with owner-only record rules and optional company fallback.
* **Interactions API Streaming**: Live ``step.delta`` text + thinking trace streaming, function calling mapped to ``ai.skill``, and Google Search grounding citations.
* **Configurable Residency**: Defaults to ``store=False`` (Odoo DB owns history); opt-in ``store=True`` enables ``previous_interaction_id`` chaining.
* **Multimodal & Embeddings**: Inline/Files API attachment bridge and ``gemini-embedding-2`` vector generation.
* **Usage Telemetry (``ai.usage.log``)**: Per-turn token and estimated cost tracking.
    """,
    'author': 'ANSIS Pte Ltd',
    'website': 'https://github.com/ansis-ai/ansis_ai',
    'license': 'LGPL-3',
    'development_status': 'Beta',
    'maintainers': ['lohwswilson'],
    'depends': [
        'ansis_ai_base',
    ],
    'external_dependencies': {
        'python': ['google-genai'],
    },
    'data': [
        'data/llm_provider_gemini_data.xml',
        'views/llm_provider_gemini_views.xml',
    ],
    'installable': True,
    'application': False,
    'auto_install': False,
}
