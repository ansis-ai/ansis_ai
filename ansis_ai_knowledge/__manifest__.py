# -*- coding: utf-8 -*-
{
    'name': 'Ansis AI Agent: pgvector Knowledge Base (RAG & Semantic Search)',
    'version': '18.0.1.0.0',
    'category': 'Productivity/Artificial Intelligence',
    'summary': 'Enterprise pgvector Knowledge Base and Semantic Search for AI Virtual Users in Odoo 18.',
    'description': """
Ansis AI Agent: pgvector Knowledge Base & Semantic Search (RAG)
===============================================================
Enables high-performance vector retrieval-augmented generation (RAG) for AI Virtual Users:

* **PostgreSQL pgvector Integration**: Native cosine similarity search with HNSW indexing (1536 dimensions).
* **Knowledge Collections & Chunks (`ai.knowledge.chunk`)**: Organize company policies, product manuals, SOPs, and FAQ documents.
* **Asynchronous Vector Generation**: Non-blocking embedding generation via `queue_job`.
* **Semantic Search Tool (`odoo_knowledge_search`)**: Built-in tool for agents to retrieve relevant chunks dynamically.
* **Automatic Fallback**: Pure Python cosine similarity calculation if pgvector extension is not installed.
    """,
    'author': 'ANSIS Pte Ltd',
    'website': 'https://github.com/ansis-ai/ansis_ai',
    'license': 'LGPL-3',
    'development_status': 'Beta',
    'maintainers': ['lohwswilson'],
    'depends': [
        'ansis_ai_base',
    ],
    'data': [
        'security/ir.model.access.csv',
        'data/ai_skill_data.xml',
        'views/ai_knowledge_views.xml',
        'views/res_users_views.xml',
    ],
    'post_init_hook': 'post_init_hook',
    'uninstall_hook': 'uninstall_hook',
    'installable': True,
    'application': False,
    'auto_install': False,
}
