# Discuss & Chatter Integration

Provided by **`ansis_ai_discuss`**, this addon connects AI Virtual Users natively into Odoo's messaging layer (`mail` / `discuss.channel` / `mail.message`).

---

## 1. 1:1 Direct Messages

- Open **Discuss** and start a direct message with any enabled AI Virtual User (`res.users`).
- Sending a message automatically enqueues an asynchronous `queue_job` reasoning run (`ai.agent.processor`), keeping Odoo web workers responsive while posting replies directly back to the DM thread.

---

## 2. Channel & Record `@Mentions`

- Mention **`@AgentName`** inside any Discuss channel or business document chatter (e.g., Sales Orders, Invoices, Helpdesk Tickets, Projects).
- Context from the linked channel or record thread is passed to the agent session so the assistant replies accurately inside the same conversation.

---

## 3. Interactive Approval Notifications

When a requested action requires human confirmation (`ai.agent.approval`), `ansis_ai_discuss` surfaces real-time approval notifications inside the relevant Discuss channel so reviewers can inspect and approve/reject promptly.
