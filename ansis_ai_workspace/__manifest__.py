# -*- coding: utf-8 -*-
{
    'name': 'Ansis AI: Conduit Agent Workspace (OWL 2 & Quick-Ask)',
    'version': '18.0.1.0.0',
    'category': 'Productivity/Artificial Intelligence',
    'summary': 'Conduit-style 3-pane AI Agent Workspace, live SSE streaming, inline Needs You approvals, and global Systray Quick-Ask Drawer.',
    'description': """
Ansis AI: Conduit Agent Workspace
=================================
Modern 3-pane OWL 2 AI agent workspace inside Odoo 18 inspired by Hermes Conduit Desktop:

* **Full-Screen 3-Pane Workspace**: Left icon rail, Bots & Chats sidebar (pin/search/archive), live SSE streaming transcript, and collapsible right context panel.
* **Global Systray Quick-Ask Drawer (``Alt+Shift+A``)**: Ask from any Odoo view with auto-detected active record ``Viewing`` chip.
* **Inline Needs You Approvals**: Pause risky ERP mutations behind ``Allow once`` / ``Allow for this chat`` / ``Deny`` and clarification cards.
* **Multimodal & Grounded**: Drag/drop/paste PDFs, images, CSVs, and audio; toggle Google Search grounding with citations.
* **BYOK Settings**: Per-user encrypted Gemini API key management directly in-workspace.
    """,
    'author': 'ANSIS Pte Ltd',
    'website': 'https://github.com/ansis-ai/ansis_ai',
    'license': 'LGPL-3',
    'development_status': 'Beta',
    'maintainers': ['lohwswilson'],
    'depends': [
        'ansis_ai_base',
        'web',
        'bus',
        'mail',
    ],
    'data': [
        'security/ir.model.access.csv',
        'data/ai_workspace_bot_data.xml',
        'views/workspace_menus.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'ansis_ai_workspace/static/src/scss/workspace.scss',
            'ansis_ai_workspace/static/src/services/sse_client.js',
            'ansis_ai_workspace/static/src/services/markdown.js',
            'ansis_ai_workspace/static/src/services/workspace_store.js',
            'ansis_ai_workspace/static/src/components/left_rail.xml',
            'ansis_ai_workspace/static/src/components/left_rail.js',
            'ansis_ai_workspace/static/src/components/chat_sidebar.xml',
            'ansis_ai_workspace/static/src/components/chat_sidebar.js',
            'ansis_ai_workspace/static/src/components/approval_card.xml',
            'ansis_ai_workspace/static/src/components/approval_card.js',
            'ansis_ai_workspace/static/src/components/message_bubble.xml',
            'ansis_ai_workspace/static/src/components/message_bubble.js',
            'ansis_ai_workspace/static/src/components/composer.xml',
            'ansis_ai_workspace/static/src/components/composer.js',
            'ansis_ai_workspace/static/src/components/chat_stage.xml',
            'ansis_ai_workspace/static/src/components/chat_stage.js',
            'ansis_ai_workspace/static/src/components/context_panel.xml',
            'ansis_ai_workspace/static/src/components/context_panel.js',
            'ansis_ai_workspace/static/src/components/byok_settings.xml',
            'ansis_ai_workspace/static/src/components/byok_settings.js',
            'ansis_ai_workspace/static/src/components/settings_app.xml',
            'ansis_ai_workspace/static/src/components/settings_app.js',
            'ansis_ai_workspace/static/src/components/workspace_app.xml',
            'ansis_ai_workspace/static/src/components/workspace_app.js',
            'ansis_ai_workspace/static/src/components/quick_ask_drawer.xml',
            'ansis_ai_workspace/static/src/components/quick_ask_drawer.js',
            'ansis_ai_workspace/static/src/components/systray_button.xml',
            'ansis_ai_workspace/static/src/components/systray_button.js',
        ],
    },
    'installable': True,
    'application': True,
    'auto_install': False,
}
