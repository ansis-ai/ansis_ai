# -*- coding: utf-8 -*-
{
    'name': 'Ansis AI Agent: Core Engine (Hermes Virtual Users & Planning)',
    'version': '18.0.1.0.0',
    'category': 'Productivity/Artificial Intelligence',
    'summary': 'Core AI Virtual User Engine: res.users Agents, SOUL.md & USER.md, Skill Sandboxing, Subagent Delegation, Session Todo Planning, Action Approvals & Scheduled Crons.',
    'description': """
Ansis AI Agent: Core Engine
===========================
The foundational engine for AI Virtual Users in Odoo 18, providing full Hermes-style autonomous agent capabilities:

* **Virtual User AI Agents (`res.users`)**: First-class user identities with `SOUL.md`, role templates, and security groups.
* **Skill Execution Engine (`ai.skill`)**: Python methods & composite pipelines with JSON schema validation and `self.env(user=human_user)` execution.
* **Hermes Planning (`ai.agent.todo`)**: In-session task decomposition and progress tracking.
* **Sub-Agent Delegation (`ai.agent.subtask`)**: Isolated child subagent execution with synthesized parent results.
* **Human-in-the-Loop Approvals (`ai.agent.approval`)**: Interactive action confirmation before executing risky skills.
* **Long-Term Memory Store (`ai.agent.memory` & `ai.user.profile`)**: `MEMORY.md` & `USER.md` curation.
* **Autonomous Scheduled Jobs (`ai.agent.cron`)**: Recurring agent background workflows.
* **LLM Provider Abstraction (`llm.provider`)**: Hermes 3, OpenAI, Anthropic, Ollama, and generic OpenAI APIs.
    """,
    'author': 'ANSIS Pte Ltd',
    'website': 'https://github.com/ansis-ai/ansis_ai',
    'license': 'LGPL-3',
    'development_status': 'Beta',
    'maintainers': ['lohwswilson'],
    'depends': [
        'base',
        'mail',
        'queue_job',
    ],
    'external_dependencies': {
        'python': ['requests', 'cryptography'],
    },
    'post_init_hook': 'post_init_hook',
    'data': [
        'security/ai_security_groups.xml',
        'security/ir.model.access.csv',
        'security/ai_record_rules.xml',
        'data/ir_config_parameter_data.xml',
        'data/llm_model_price_data.xml',
        'data/llm_provider_data.xml',
        'data/ai_skill_data.xml',
        'data/ai_agent_role_data.xml',
        'data/ai_starter_erp_skills.xml',
        'views/ai_menus.xml',
        'views/ai_skill_views.xml',
        'views/ai_mcp_server_views.xml',
        'views/ai_agent_role_views.xml',
        'views/ai_agent_session_views.xml',
        'views/ai_agent_subtask_views.xml',
        'views/ai_agent_approval_views.xml',
        'views/ai_agent_cron_views.xml',
        'views/ai_agent_memory_views.xml',
        'views/ai_user_profile_views.xml',
        'views/ai_agent_run_views.xml',
        'views/ai_user_api_key_views.xml',
        'views/ai_usage_log_views.xml',
        'views/llm_model_price_views.xml',
        'views/llm_provider_views.xml',
        'views/res_users_views.xml',
        'views/res_config_settings_views.xml',
    ],
    'demo': [
        'demo/demo_agents.xml',
    ],
    'installable': True,
    'application': True,
    'auto_install': False,
}
