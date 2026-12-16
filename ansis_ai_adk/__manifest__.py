# -*- coding: utf-8 -*-
{
    'name': 'Ansis AI: Google ADK Multi-Agent & Multi-Model Runtime',
    'version': '18.0.1.0.0',
    'category': 'Productivity/Artificial Intelligence',
    'summary': 'Pluggable Google ADK runtime behind ai.workspace.adapter with LiteLLM multi-model orchestration, Sequential/Parallel/Loop multi-agent workflows, pgvector memory, and Needs You approvals.',
    'description': """
Ansis AI: Google ADK Multi-Agent & Multi-Model Runtime
======================================================
Integrates Google Agent Development Kit (``google-adk``) and ``litellm`` behind
the ``ansis_ai_base`` ``ai.workspace.adapter`` boundary while preserving the full
Conduit OWL 2 workspace experience:

* **Multi-Model Orchestration**: Native Google Gemini (with isolated per-user BYOK clients) plus Ollama Cloud (``https://ollama.com/v1``), local Ollama, OpenAI, Anthropic Claude, and OpenAI-compatible gateways via ``LiteLlm``.
* **Multi-Agent Workflows**: Configure ``LlmAgent``, ``SequentialAgent``, ``ParallelAgent``, and ``LoopAgent`` pipelines directly on Odoo Virtual Agents (``res.users``).
* **Odoo-Native ADK Services**: Short-lived cursor ``OdooSessionService`` and ``pgvector``-backed ``OdooPgVectorMemoryService``.
* **Shared Guardrails & Telemetry**: ``SOUL.md`` + ``AGENTS.md`` instructions, ``before_tool_callback`` Needs You human-in-the-loop approvals, and ``after_model_callback`` per-call cost/token tracking in ``ai.usage.log``.
    """,
    'author': 'ANSIS Pte Ltd',
    'website': 'https://github.com/ansis-ai/ansis_ai',
    'license': 'LGPL-3',
    'development_status': 'Beta',
    'maintainers': ['lohwswilson'],
    'depends': [
        'ansis_ai_base',
        'ansis_ai_workspace',
    ],
    'external_dependencies': {
        'python': ['google.adk', 'litellm'],
    },
    'data': [
        'views/res_users_views.xml',
    ],
    'installable': True,
    'application': False,
    'auto_install': False,
}
