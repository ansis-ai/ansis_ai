# -*- coding: utf-8 -*-
{
    'name': 'Ansis AI Agent: Discuss & Chatter Integration',
    'version': '18.0.1.0.0',
    'category': 'Productivity/Artificial Intelligence',
    'summary': 'Seamless Discuss and Chatter integration for AI Virtual Users (1:1 DMs, @Mentions, Action Approvals).',
    'description': """
Ansis AI Agent: Discuss & Chatter Integration
=============================================
Enables conversational interaction with AI Virtual Users across Odoo Discuss:

* **Direct Messages (1:1 Chat)**: Message any AI Virtual User to automatically trigger asynchronous reasoning via `queue_job`.
* **Group & Project Mentions**: Mention `@AgentName` in channels or record chatters to invoke the agent.
* **Interactive Approval Alerts**: Real-time action approval notifications in Discuss channels.
    """,
    'author': 'Antigravity / Ansis Community',
    'website': 'https://github.com/lohwswilson/ansis',
    'license': 'LGPL-3',
    'depends': [
        'ansis_ai_base',
        'mail',
    ],
    'data': [],
    'installable': True,
    'application': False,
    'auto_install': False,
}
