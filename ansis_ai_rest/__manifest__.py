# -*- coding: utf-8 -*-
{
    'name': 'Ansis AI Agent: REST API & FastAPI Gateway',
    'version': '18.0.1.0.0',
    'category': 'Productivity/Artificial Intelligence',
    'summary': 'High-performance REST API Gateway for AI Virtual Users (OCA FastAPI with Live Token Streaming & OCA base_rest).',
    'description': """
Ansis AI Agent: REST API & FastAPI Gateway
==========================================
Exposes modern, high-performance REST APIs for external Hermes agents, CLI tools, and webhooks:

* **OCA `fastapi` Integration**:
  - `POST /api/v1/ai/agent/chat`: Standard chat completion endpoint.
  - `POST /api/v1/ai/agent/chat/stream`: Live token-by-token streaming via Server-Sent Events (SSE / StreamingResponse).
  - `POST /api/v1/ai/agent/tools/execute`: Execute tools directly under human user security context.
  - `GET /api/v1/ai/agent/session/{id}/history`: Retrieve structured conversation history.
  - `POST /api/v1/ai/knowledge/search`: Vector cosine similarity search across pgvector knowledge chunks.
  - Automatic Interactive Swagger UI (`/api/v1/docs`) & ReDoc (`/api/v1/redoc`).

* **OCA `base_rest` Services**: Standardized REST services for agent runs and knowledge search.
* **Native JSON HTTP Endpoints**: Lightweight fallback for simple curl scripts and webhooks.
    """,
    'author': 'ANSIS Pte Ltd',
    'website': 'https://github.com/ansis-ai/ansis_ai',
    'license': 'LGPL-3',
    'development_status': 'Beta',
    'maintainers': ['lohwswilson'],
    'depends': [
        'ansis_ai_base',
        'base_rest',
        'fastapi',
    ],
    'external_dependencies': {
        'python': ['pydantic', 'requests'],
    },
    'data': [
        'data/fastapi_endpoint_data.xml',
    ],
    'installable': True,
    'application': False,
    'auto_install': False,
}
