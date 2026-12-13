# -*- coding: utf-8 -*-
{
    'name': 'ANSIS AI Discuss Bridge',
    'version': '18.0.2.0.0',
    'category': 'Productivity/AI',
    'summary': 'Live Streaming AI Chats & Inline Needs-You Cards in Odoo Discuss',
    'description': """
ANSIS AI Discuss Bridge
=======================
Integrates AI Virtual Agents directly into native Odoo Discuss 1:1 Direct Messages
and Channel @mentions using the shared cursor-safe streaming engine:
- Real-time chunk streaming into Discuss threads (Gemini, Ollama Cloud, OpenAI, Claude, ADK)
- Inline "Needs You" approval & clarification cards inside mail.Message
- One-click "Chat in Discuss" from AI Virtual Agent configuration
    """,
    'author': 'ANSIS AI / Wilson Loh',
    'website': 'https://ansis.com',
    'license': 'LGPL-3',
    'depends': ['ansis_ai_base', 'mail'],
    'data': [
        'views/res_users_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'ansis_ai_discuss/static/src/core/common/**/*',
        ],
    },
    'installable': True,
    'application': False,
}
