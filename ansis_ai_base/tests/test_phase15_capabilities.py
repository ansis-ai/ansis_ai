# -*- coding: utf-8 -*-
import json
from unittest.mock import MagicMock, patch

from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


def _vec1536(hot_idx):
    v = [0.0] * 1536
    v[hot_idx] = 1.0
    return v


@tagged('post_install', '-at_install', 'ansis_ai_base')
class TestPhase15Capabilities(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        group_user = cls.env.ref('ansis_ai_base.group_ai_agent_user')
        cls.user = cls.env['res.users'].create({
            'name': 'Phase 1.5 Tester',
            'login': 'p15_tester',
            'email': 'p15@example.com',
            'groups_id': [(6, 0, [group_user.id])],
        })
        cls.other_user = cls.env['res.users'].create({
            'name': 'Phase 1.5 Other',
            'login': 'p15_other',
            'email': 'p15_other@example.com',
            'groups_id': [(6, 0, [group_user.id])],
        })
        cls.partner = cls.env['res.partner'].create({'name': 'Cost Attribution Partner'})
        cls.agent = cls.env['res.users'].create({
            'name': 'Phase 1.5 Virtual Bot',
            'login': 'p15_bot',
            'email': 'p15_bot@example.com',
            'is_ai_agent': True,
            'agent_soul': 'Be precise, structured, and cite Odoo records.',
            'agent_agents_md': '1. Never fabricate figures.\n2. Always ask approval before writes.',
        })

    def test_01_ollama_cloud_sse_streaming_and_local_fallback(self):
        cloud_ollama = self.env['llm.provider'].create({
            'name': 'Ollama Cloud Test',
            'provider_type': 'ollama',
            'api_base': 'https://ollama.com/v1',
            'chat_model': 'gemma4:31b',
            'allow_company_fallback': False,
        })
        # Cloud Ollama without personal or company key raises UserError
        with self.assertRaises(UserError):
            cloud_ollama.resolve_api_key(user=self.user)

        # Localhost Ollama works without a key
        local_ollama = self.env['llm.provider'].create({
            'name': 'Local Ollama Test',
            'provider_type': 'ollama',
            'api_base': 'http://127.0.0.1:11434/v1',
            'chat_model': 'qwen3:8b',
        })
        self.assertEqual(local_ollama.resolve_api_key(user=self.user), 'ollama')

        # Save user Ollama Cloud BYOK & verify strict isolation
        key_rec = self.env['ai.user.api.key'].with_user(self.user).set_user_key(
            'ollama_secret_test_9988',
            user=self.user,
            provider_type='ollama',
        )
        self.assertEqual(cloud_ollama.resolve_api_key(user=self.user), 'ollama_secret_test_9988')
        self.assertFalse(
            self.env['ai.user.api.key'].with_user(self.other_user).search([('id', '=', key_rec.id)])
        )

        # Verify stream_options={"include_usage": True} & SSE delta parsing
        req_cfg = cloud_ollama._prepare_openai_stream_request(
            messages=[{'role': 'user', 'content': 'Hi Ollama'}],
            human_user=self.user,
        )
        self.assertEqual(req_cfg['endpoint'], 'https://ollama.com/v1/chat/completions')
        self.assertTrue(req_cfg['payload']['stream'])
        self.assertEqual(req_cfg['payload']['stream_options'], {'include_usage': True})

        sse_lines = [
            'data: {"choices":[{"delta":{"reasoning_content":"Thinking..."}}]}',
            'data: {"choices":[{"delta":{"content":"Hello "}}]}',
            'data: {"choices":[{"delta":{"content":"Cloud!"}}]}',
            'data: {"choices":[{"delta":{"tool_calls":[{"index":0,"id":"tc_1","function":{"name":"odoo_read","arguments":"{\\"a\\":"}}]}}]}',
            'data: {"choices":[{"delta":{"tool_calls":[{"index":0,"function":{"arguments":"1}"}}]}}]}',
            'data: {"choices":[],"usage":{"prompt_tokens":120,"completion_tokens":35,"total_tokens":155}}',
            'data: [DONE]',
        ]
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.iter_lines.return_value = iter(sse_lines)
        mock_resp.raise_for_status.return_value = None

        with patch('odoo.addons.ansis_ai_base.models.llm_provider.requests.post', return_value=mock_resp):
            events = list(cloud_ollama.chat_completion_stream(
                messages=[{'role': 'user', 'content': 'Hi Ollama'}],
                human_user=self.user,
            ))

        ev_types = [e['type'] for e in events]
        self.assertEqual(ev_types.count('token'), 2)
        self.assertIn('thought', ev_types)
        self.assertIn('tool_call', ev_types)
        done_ev = [e for e in events if e['type'] == 'done'][0]
        self.assertEqual(done_ev['content'], 'Hello Cloud!')
        self.assertEqual(done_ev['thought'], 'Thinking...')
        self.assertEqual(done_ev['usage']['prompt_tokens'], 120)
        self.assertEqual(done_ev['usage']['completion_tokens'], 35)
        self.assertEqual(done_ev['tool_calls'][0]['function']['name'], 'odoo_read')
        self.assertEqual(done_ev['tool_calls'][0]['function']['arguments'], '{"a":1}')

    def test_02_pricing_and_per_message_task_record_attribution(self):
        sess = self.env['ai.agent.session'].create({
            'name': 'Billing Ledger Session',
            'user_id': self.user.id,
            'agent_id': self.agent.id,
        })
        msg = sess.append_message(role='assistant', content='Cost tracked answer.', user_id=self.agent.id)
        todo = self.env['ai.agent.todo'].create({
            'todo_id': 'task_q4',
            'content': 'Reconcile Q4 Invoices',
            'session_id': sess.id,
            'assignee_agent_id': self.agent.id,
        })

        # Create explicit model price rule ($2 / 1M in, $8 / 1M out)
        self.env['llm.model.price'].create({
            'name': 'Custom Test Model',
            'provider_type': 'openai',
            'model_name': 'gpt-test-pro-2026',
            'billing_mode': 'per_token',
            'input_cost_per_1m': 2.0,
            'output_cost_per_1m': 8.0,
        })
        self.env['llm.model.price'].create({
            'name': 'Subscription Plan Model',
            'provider_type': 'ollama',
            'model_name': 'gemma4:sub-31b',
            'billing_mode': 'subscription',
            'input_cost_per_1m': 5.0,
            'output_cost_per_1m': 10.0,
        })

        log1 = self.env['ai.usage.log'].record_usage(
            user_id=self.user.id,
            model_name='gpt-test-pro-2026',
            input_tokens=500000,   # $1.00
            output_tokens=250000,  # $2.00
            session_id=sess.id,
            message_id=msg.id,
            todo_id=todo.id,
            agent_id=self.agent.id,
            provider_type='openai',
            res_model='res.partner',
            res_id=self.partner.id,
            duration_ms=1450,
        )
        self.assertEqual(log1.billing_mode, 'per_token')
        self.assertAlmostEqual(log1.estimated_cost_usd, 3.0, places=5)
        self.assertEqual(msg.input_tokens, 500000)
        self.assertEqual(msg.output_tokens, 250000)
        self.assertAlmostEqual(msg.estimated_cost_usd, 3.0, places=5)
        self.assertEqual(msg.duration_ms, 1450)
        self.assertEqual(sess.total_tokens_used, 750000)
        self.assertAlmostEqual(sess.total_cost_usd, 3.0, places=5)
        self.assertEqual(todo.total_tokens_used, 750000)
        self.assertAlmostEqual(todo.total_cost_usd, 3.0, places=5)
        self.assertEqual(log1.res_model, 'res.partner')
        self.assertEqual(log1.res_id, self.partner.id)

        # Subscription billing mode reports $0 API metered cost despite token counts
        log_sub = self.env['ai.usage.log'].record_usage(
            user_id=self.user.id,
            model_name='gemma4:sub-31b',
            input_tokens=100000,
            output_tokens=50000,
            session_id=sess.id,
            provider_type='ollama',
        )
        self.assertEqual(log_sub.billing_mode, 'subscription')
        self.assertEqual(log_sub.estimated_cost_usd, 0.0)
        self.assertEqual(sess.total_tokens_used, 900000)

    def test_03_soul_agents_md_and_pgvector_semantic_memory(self):
        emb_provider = self.env['llm.provider'].create({
            'name': 'Embedding Test Provider',
            'provider_type': 'openai',
            'embedding_model': 'text-embedding-test',
            'api_key': 'sk-test-emb',
            'active': True,
        })
        self.agent.write({'agent_provider_id': emb_provider.id})

        def _fake_embed(text_input, **kwargs):
            txt = (text_input or '').lower()
            if 'currency' in txt or 'sgd' in txt:
                return _vec1536(0)
            return _vec1536(1)

        with patch.object(type(emb_provider), 'generate_embedding', side_effect=_fake_embed):
            mem_model = self.env['ai.agent.memory']
            m_curr = mem_model.upsert_memory(
                user_id=self.user.id,
                key='reporting_currency',
                value='Always format Malaysian vs Singapore consolidated reports in SGD.',
                importance=8.0,
                agent_id=self.agent.id,
                memory_type='preference',
            )
            m_ship = mem_model.upsert_memory(
                user_id=self.user.id,
                key='warehouse_cutoff',
                value='Daily courier pickup cutoff is 16:30 SGT.',
                importance=6.0,
                agent_id=self.agent.id,
                memory_type='policy',
            )
            self.assertEqual(m_curr.embedding_status, 'ready')
            self.assertEqual(m_ship.embedding_status, 'ready')

            hits = mem_model.semantic_search(
                user=self.user,
                query_text='What currency should financial reports use?',
                limit=2,
                threshold=0.5,
                provider=emb_provider,
            )
            self.assertTrue(hits)
            self.assertEqual(hits[0].id, m_curr.id)

            self.agent.write({
                'agent_reference_md': '## Chart of Accounts\nSECRET_CATALOG_DETAIL_XYZ\n\n## HR Leave Policy\nAnnual leave: 18 days.',
            })
            prompt = self.agent.build_system_prompt(
                self.user,
                query_text='What currency should financial reports use?',
            )
            self.assertIn('## 1. IDENTITY & SOUL (SOUL.md)', prompt)
            self.assertIn('- **Agent Name**: Phase 1.5 Virtual Bot', prompt)
            self.assertIn('Be precise, structured', prompt)
            self.assertIn('## 2. OPERATING RULES (AGENTS.md)', prompt)
            self.assertIn('Always ask approval before writes', prompt)
            self.assertIn('odoo_read_agent_reference', prompt)
            self.assertNotIn('SECRET_CATALOG_DETAIL_XYZ', prompt)  # Never auto-injected
            self.assertIn('reporting_currency', prompt)
            self.assertIn('SGD', prompt)

            ref_skill = self.env.ref('ansis_ai_base.skill_read_agent_reference')
            ref_res = ref_skill.execute({'query': 'chart'}, human_user=self.user, agent_user=self.agent)
            self.assertTrue(ref_res['success'])
            self.assertTrue(ref_res['result']['has_reference'])
            self.assertIn('SECRET_CATALOG_DETAIL_XYZ', ref_res['result']['reference_md'])
            self.assertNotIn('HR Leave Policy', ref_res['result']['reference_md'])

    def test_04_http_api_cli_and_mcp_tools(self):
        # 1. HTTP API SSRF guard + mocked authenticated call
        http_skill = self.env['ai.skill'].create({
            'name': 'Test External HTTP API',
            'code': 'test_http_lookup',
            'description': 'Fetch external JSON items by query.',
            'skill_type': 'http_api',
            'http_method': 'GET',
            'http_url_template': 'https://api.example.com/v1/items?q={query}',
            'http_token_input': 'tok_http_secret_123',
            'approval_required': False,
        })
        self.assertTrue(http_skill.encrypted_http_token)
        self.assertNotIn('tok_http_secret_123', http_skill.encrypted_http_token)

        ssrf_skill = self.env['ai.skill'].create({
            'name': 'SSRF Attempt Skill',
            'code': 'test_ssrf_block',
            'description': 'Blocked SSRF attempt.',
            'skill_type': 'http_api',
            'http_method': 'GET',
            'http_url_template': 'http://127.0.0.1:8080/internal',
            'approval_required': False,
        })
        ssrf_res = ssrf_skill.execute({}, human_user=self.user, agent_user=self.agent)
        self.assertFalse(ssrf_res['success'])
        self.assertIn('blocked', ssrf_res['error'].lower())

        mock_http_resp = MagicMock()
        mock_http_resp.status_code = 200
        mock_http_resp.text = '{"items": ["SKU-1"]}'
        mock_http_resp.json.return_value = {'items': ['SKU-1']}
        with patch('odoo.addons.ansis_ai_base.models.ai_skill.requests.request', return_value=mock_http_resp) as m_req:
            http_res = http_skill.execute({'query': 'serum a'}, human_user=self.user, agent_user=self.agent)
            self.assertTrue(http_res['success'])
            self.assertEqual(http_res['result']['response'], {'items': ['SKU-1']})
            call_kwargs = m_req.call_args.kwargs
            self.assertEqual(call_kwargs['headers']['Authorization'], 'Bearer tok_http_secret_123')

        # 2. Sandboxed CLI tool: binary allowlist + Needs You approval + shell=False execution
        cli_bad = self.env['ai.skill'].create({
            'name': 'Disallowed Binary',
            'code': 'test_cli_bad',
            'description': 'Blocked binary.',
            'skill_type': 'cli_command',
            'cli_binary': 'rm',
            'cli_args_template': '["-rf", "/"]',
            'approval_required': False,
        })
        bad_res = cli_bad.execute({}, human_user=self.user, agent_user=self.agent)
        self.assertFalse(bad_res['success'])
        self.assertIn('ansis_ai.cli_allowed_binaries', bad_res['error'])

        sess = self.env['ai.agent.session'].with_user(self.user).create({
            'name': 'CLI & MCP Approval Session',
            'user_id': self.user.id,
            'agent_id': self.agent.id,
        })
        cli_ok = self.env['ai.skill'].create({
            'name': 'Safe Python Version Check',
            'code': 'test_cli_python',
            'description': 'Run safe python snippet.',
            'skill_type': 'cli_command',
            'cli_binary': 'python3',
            'cli_args_template': '["-c", "print(\'ansis-cli-ok\')"]',
            'approval_required': True,
        })
        self.assertTrue(cli_ok.approval_required)  # Secure default
        paused = cli_ok.execute({}, human_user=self.user, agent_user=self.agent, session=sess)
        self.assertTrue(paused['approval_required'])
        approval = self.env['ai.agent.approval'].browse(paused['approval_id'])
        approval.with_user(self.user).action_approve_with_scope(scope='once')
        exec_after_grant = json.loads(approval.action_result)
        self.assertTrue(exec_after_grant['success'])
        self.assertEqual(exec_after_grant['result']['returncode'], 0)
        self.assertIn('ansis-cli-ok', exec_after_grant['result']['stdout'])

        # 3. Remote MCP server sync + tool call
        mcp = self.env['ai.mcp.server'].create({
            'name': 'Demo Remote MCP',
            'url': 'https://mcp.example.com/rpc',
            'auth_token_input': 'mcp_bearer_999',
        })
        with patch.object(type(mcp), '_mcp_rpc_call', return_value={
            'tools': [{
                'name': 'inventory_lookup',
                'description': 'Check external warehouse stock',
                'inputSchema': {'type': 'object', 'properties': {'sku': {'type': 'string'}}},
            }],
        }):
            mcp.action_sync_tools()

        synced_skill = self.env['ai.skill'].search([('mcp_server_id', '=', mcp.id), ('mcp_tool_name', '=', 'inventory_lookup')])
        self.assertTrue(synced_skill)
        self.assertEqual(synced_skill.skill_type, 'mcp_tool')
        synced_skill.write({'approval_required': False})

        with patch.object(type(mcp), '_mcp_rpc_call', return_value={
            'isError': False,
            'content': [{'type': 'text', 'text': 'Stock: 42 units'}],
        }):
            mcp_res = synced_skill.execute({'sku': 'BE-01'}, human_user=self.user, agent_user=self.agent)
            self.assertTrue(mcp_res['success'])
            self.assertIn('42 units', mcp_res['result']['content'][0]['text'])
