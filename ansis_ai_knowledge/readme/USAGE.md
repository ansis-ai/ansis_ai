1. Open **AI Agents → Knowledge Base → Collections** to create a knowledge collection and import attachments or write Markdown chunks under **AI Agents → Knowledge Base → All Chunks**.
2. Generate embeddings (queued via `queue_job` or triggered from chunk actions) using an active embedding provider (e.g., Google `gemini-embedding-2` or Ollama).
3. Ensure the `odoo_knowledge_search` skill is assigned to your Virtual Agents (`AI Agents → AI Virtual Agents → Assigned Skills & Tools`) so agents can retrieve relevant chunks during Discuss or Workspace chats.
