# Security & Human-in-the-Loop Approvals

AI safety inside Odoo starts with enforcing ERP record rules and requiring explicit human confirmation on sensitive mutations.

---

## 1. Security Groups (`ai_security_groups.xml`)

| Group XML ID | Category | Scope |
| :--- | :--- | :--- |
| `ansis_ai_base.group_ai_agent_user` | `AI Agent System / User` | Interact with AI agents, manage personal memories, view own sessions & runs |
| `ansis_ai_base.group_ai_agent_manager` | `AI Agent System / Administrator` | Full administrative access to agents, roles, skills, LLM providers, knowledge collections & approval oversight |
| `ansis_ai_base.group_ai_agent` | `AI Virtual Agent Service Account` | Minimal internal service group for Virtual AI `res.users` accounts |

Multi-user record rules (`security/ai_record_rules.xml`) isolate personal sessions, memories, and runs per owner while permitting administrators full governance access.

---

## 2. Human Security Context (`self.env(user=human_user)`)

Agents never borrow administrator privileges when performing ERP queries or actions for a user. Skills execute inside `self.env(user=human_user)` so every Odoo `ir.rule` and model ACL belonging to the human requester stays active.

---

## 3. Approval Gates (`ai.agent.approval`)

Sensitive skills pause and create an **`ai.agent.approval`** record detailing the pending tool, target model/record, and arguments. Execution resumes only after an authorized user clicks **Approve** (or aborts cleanly if rejected).
