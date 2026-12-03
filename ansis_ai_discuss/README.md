# Ansis AI Agent: Discuss & Chatter (`ansis_ai_discuss`)

**Ansis AI Discuss** enables seamless conversational interaction with AI Virtual Users in Odoo 18.

## Features
- **1-on-1 Direct Chat**: Message any AI Virtual User in Discuss to trigger autonomous reasoning.
- **@Mentions**: Tag `@AgentName` in channels or chatter to invoke the agent.
- **Asynchronous Execution**: Uses `queue_job` so Discuss never hangs or times out.

## Dependencies
- `ansis_ai_base`, `mail`
