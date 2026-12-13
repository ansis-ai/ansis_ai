# -*- coding: utf-8 -*-
import asyncio
import json
import os
from unittest.mock import patch

from google.adk.models.lite_llm import LiteLlm
from google.adk.models.llm_response import LlmResponse
from google.genai import types
from odoo.tests.common import TransactionCase, tagged

from odoo.addons.ansis_ai_adk.models.adk_model_factory import (
    OdooByokGemini,
    build_adk_model,
    strip_litellm_prefix,
)
from odoo.addons.ansis_ai_adk.models.adk_services import (
    OdooPgVectorMemoryService,
    OdooSessionService,
)
from odoo.addons.ansis_ai_workspace.controllers.workspace_controller import _stream_turn_events


def _parse_sse(chunks):
    events = []
    for raw in chunks:
        for block in raw.split('\n\n'):
            if not block.strip():
                continue
            ev_name = 'message'
            data_str = ''
            for line in block.splitlines():
                if line.startswith('event:'):
                    ev_name = line[6:].strip()
                elif line.startswith('data:'):
                    data_str += line[5:].strip()
            events.append((ev_name, json.loads(data_str) if data_str else {}))
    return events


def _usage_meta(prompt_tok=0, out_tok=0, thought_tok=0, cached_tok=0):
    return types.GenerateContentResponseUsageMetadata(
        prompt_token_count=prompt_tok,
        candidates_token_count=out_tok,
        thoughts_token_count=thought_tok or None,
        cached_content_token_count=cached_tok or None,
        total_token_count=prompt_tok + out_tok + (thought_tok or 0),
    )


@tagged('post_install', '-at_install', 'ansis_ai_adk')
class TestAnsisAIAdkRuntime(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        group_user = cls.env.ref('ansis_ai_base.group_ai_agent_user')
        group_partner_mgr = cls.env.ref('base.group_partner_manager')
        cls.human_user = cls.env['res.users'].create({
            'name': 'ADK Human Tester',
            'login': 'adk_human_tester',
            'email': 'adk_tester@example.com',
            'groups_id': [(6, 0, [group_user.id, group_partner_mgr.id])],
        })
        cls.other_user = cls.env['res.users'].create({
            'name': 'ADK Other Tester',
            'login': 'adk_other_tester',
            'email': 'adk_other@example.com',
            'groups_id': [(6, 0, [group_user.id])],
        })

        cls.partner = cls.env['res.partner'].create({
            'name': 'ADK Test Partner Ltd',
            'email': 'partner_adk@example.com',
        })

        cls.gemini_provider = cls.env['llm.provider'].create({
            'name': 'ADK Gemini Provider',
            'provider_type': 'gemini',
            'chat_model': 'gemini-4-hydrogen',
            'embedding_model': '',
            'sequence': 1,
            'active': True,
        })
        cls.ollama_cloud_provider = cls.env['llm.provider'].create({
            'name': 'ADK Ollama Cloud Provider',
            'provider_type': 'ollama',
            'api_base': 'https://ollama.com/v1',
            'chat_model': 'gemma4:31b',
            'embedding_model': '',
            'sequence': 2,
            'active': True,
        })

        cls.env['ai.user.api.key'].set_user_key(
            'AIzaAdkHumanKey9999', user=cls.human_user, provider_type='gemini'
        )
        cls.env['ai.user.api.key'].set_user_key(
            'ollama-cloud-adk-key-1111', user=cls.human_user, provider_type='ollama'
        )

        cls.read_skill = cls.env['ai.skill'].search([
            ('code', '=', 'odoo_search_read'),
        ], limit=1)
        if not cls.read_skill:
            cls.read_skill = cls.env['ai.skill'].create({
                'name': 'Test Search Read',
                'code': 'test_adk_search_read',
                'description': 'Search Odoo records cleanly.',
                'input_schema': json.dumps({
                    'type': 'object',
                    'properties': {
                        'model': {'type': 'string'},
                        'limit': {'type': 'integer'},
                    },
                    'required': ['model'],
                }),
                'skill_type': 'python_method',
                'model_id': cls.env['ir.model']._get_id('ai.skill'),
                'method_name': 'skill_helper_search_read',
                'approval_required': False,
            })

        cls.high_impact_skill = cls.env['ai.skill'].create({
            'name': 'ADK Risky Partner Update',
            'code': 'test_adk_update_partner',
            'description': 'High-impact update requiring Needs You approval.',
            'input_schema': json.dumps({
                'type': 'object',
                'properties': {
                    'partner_id': {'type': 'integer'},
                    'email': {'type': 'string'},
                },
                'required': ['partner_id'],
            }),
            'skill_type': 'safe_eval',
            'code_snippet': (
                "rec = env['res.partner'].browse(int(args['partner_id']))\n"
                "rec.write({'email': args.get('email') or 'updated@example.com'})\n"
                "result = {'updated': rec.id, 'email': rec.email}"
            ),
            'approval_required': True,
        })

        cls.adk_agent = cls.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'ADK Analyst Bot',
            'login': 'adk_analyst_bot',
            'is_ai_agent': True,
            'agent_runtime': 'adk',
            'adk_workflow_mode': 'single',
            'adk_enable_memory_tool': True,
            'agent_provider_id': cls.gemini_provider.id,
            'agent_soul': '# ADK Analyst Soul\nAlways verify facts in Odoo before replying.',
            'agent_agents_md': '# AGENTS.md\nNever fabricate invoice numbers or balances.',
            'agent_skill_ids': [(6, 0, [cls.read_skill.id, cls.high_impact_skill.id])],
        })

    def _run_stream(self, session_id, message='', resume_only=False, active_res_model='', active_res_id=0):
        def _with_env(fn):
            return fn(self.env(user=self.human_user))

        chunks = list(_stream_turn_events(
            with_env=_with_env,
            session_id=session_id,
            human_uid=self.human_user.id,
            prompt_text=message,
            active_res_model=active_res_model,
            active_res_id=active_res_id,
            resume_only=resume_only,
        ))
        return _parse_sse(chunks)

    def test_01_model_factory_multi_provider_and_byok_isolation(self):
        orig_google_env = os.environ.get('GOOGLE_API_KEY')
        gemini_m = build_adk_model(
            provider_type='gemini',
            chat_model='gemini-4-hydrogen',
            api_key='AIzaUserIsolatedKey123',
        )
        self.assertIsInstance(gemini_m, OdooByokGemini)
        self.assertEqual(gemini_m.model, 'gemini-4-hydrogen')
        self.assertEqual(gemini_m.client_kwargs.get('api_key'), 'AIzaUserIsolatedKey123')
        self.assertEqual(os.environ.get('GOOGLE_API_KEY'), orig_google_env)

        ollama_cloud_m = build_adk_model(
            provider_type='ollama',
            chat_model='gemma4:31b',
            api_base='https://ollama.com/v1',
            api_key='ollama-cloud-secret',
        )
        self.assertIsInstance(ollama_cloud_m, LiteLlm)
        self.assertEqual(ollama_cloud_m.model, 'openai/gemma4:31b')
        self.assertEqual(ollama_cloud_m._additional_args.get('api_base'), 'https://ollama.com/v1')
        self.assertEqual(ollama_cloud_m._additional_args.get('api_key'), 'ollama-cloud-secret')
        self.assertEqual(strip_litellm_prefix(ollama_cloud_m.model), 'gemma4:31b')

        local_ollama_m = build_adk_model(
            provider_type='ollama',
            chat_model='llama3.2',
            api_base='http://localhost:11434',
        )
        self.assertIsInstance(local_ollama_m, LiteLlm)
        self.assertEqual(local_ollama_m.model, 'ollama_chat/llama3.2')

        openai_m = build_adk_model(provider_type='openai', chat_model='gpt-4o-mini', api_key='sk-test')
        self.assertIsInstance(openai_m, LiteLlm)
        self.assertEqual(openai_m.model, 'openai/gpt-4o-mini')

        anthropic_m = build_adk_model(provider_type='anthropic', chat_model='claude-sonnet-4-20250514', api_key='ak-test')
        self.assertIsInstance(anthropic_m, LiteLlm)
        self.assertEqual(anthropic_m.model, 'anthropic/claude-sonnet-4-20250514')

        # Adapter code propagation for ADK bots
        bots = self.env['ai.workspace.adapter'].list_bots(user=self.human_user)
        adk_entry = next((b for b in bots if b['id'] == self.adk_agent.id), None)
        self.assertIsNotNone(adk_entry)
        self.assertEqual(adk_entry['adapter_code'], 'adk')

    def test_02_session_and_pgvector_memory_services(self):
        sess = self.env['ai.agent.session'].with_user(self.human_user).create({
            'name': 'ADK History & Memory Chat',
            'user_id': self.human_user.id,
            'agent_id': self.adk_agent.id,
        })
        self.assertEqual(sess.adapter_code, 'native')  # direct ORM create default
        created = self.env['ai.workspace.adapter'].with_user(self.human_user).create_session(
            user=self.human_user,
            agent_id=self.adk_agent.id,
        )
        self.assertEqual(created['adapter_code'], 'adk')

        sess.append_message(role='user', content='Remember Singapore supplier terms', user_id=self.human_user.id)
        sess.append_message(role='assistant', content='Noted, checking records.', user_id=self.adk_agent.id)

        self.env['ai.agent.memory'].sudo().create({
            'user_id': self.human_user.id,
            'agent_id': self.adk_agent.id,
            'memory_type': 'policy',
            'key': 'singapore_gst_policy',
            'value': 'Always apply 9% Singapore GST on local invoices.',
            'importance': 9.0,
        })

        def _with_env(fn):
            return fn(self.env(user=self.human_user))

        svc = OdooSessionService(with_env=_with_env, human_uid=self.human_user.id, agent_uid=self.adk_agent.id)
        mem_svc = OdooPgVectorMemoryService(with_env=_with_env, human_uid=self.human_user.id)

        loop = asyncio.new_event_loop()
        try:
            adk_sess = loop.run_until_complete(
                svc.create_session(app_name='ansis_ai_workspace', user_id=str(self.human_user.id), session_id=str(sess.id))
            )
            self.assertEqual(len(adk_sess.events), 2)
            self.assertEqual(adk_sess.events[0].content.parts[0].text, 'Remember Singapore supplier terms')

            mem_resp = loop.run_until_complete(
                mem_svc.search_memory(app_name='ansis_ai_workspace', user_id=str(self.human_user.id), query='Singapore GST')
            )
            self.assertGreaterEqual(len(mem_resp.memories), 1)
            self.assertIn('9% Singapore GST', mem_resp.memories[0].content.parts[0].text)
        finally:
            loop.close()

    def test_03_adk_streaming_tools_soul_and_usage_log(self):
        sess = self.env['ai.agent.session'].with_user(self.human_user).create({
            'name': 'ADK Runner E2E Chat',
            'user_id': self.human_user.id,
            'agent_id': self.adk_agent.id,
            'adapter_code': 'adk',
        })
        captured_requests = []
        call_idx = {'n': 0}

        async def _fake_gemini_gen(model_self, llm_request, stream=False):
            captured_requests.append(llm_request)
            call_idx['n'] += 1
            if call_idx['n'] == 1:
                # Step 1: stream thought + call read-only Odoo skill
                yield LlmResponse(
                    partial=True,
                    content=types.Content(role='model', parts=[types.Part(thought=True, text='Checking partners...')]),
                )
                yield LlmResponse(
                    partial=False,
                    model_version='gemini-4-hydrogen',
                    content=types.Content(
                        role='model',
                        parts=[
                            types.Part(thought=True, text='Checking partners...'),
                            types.Part(function_call=types.FunctionCall(
                                id='call_adk_1',
                                name=self.read_skill.code,
                                args={'model': 'res.partner', 'limit': 2},
                            )),
                        ],
                    ),
                    usage_metadata=_usage_meta(prompt_tok=200, out_tok=40, thought_tok=15),
                )
            else:
                # Step 2: stream final answer tokens + consolidated final response
                yield LlmResponse(
                    partial=True,
                    content=types.Content(role='model', parts=[types.Part(text='Found ')]),
                )
                yield LlmResponse(
                    partial=True,
                    content=types.Content(role='model', parts=[types.Part(text='partners cleanly.')]),
                )
                yield LlmResponse(
                    partial=False,
                    model_version='gemini-4-hydrogen',
                    content=types.Content(role='model', parts=[types.Part(text='Found partners cleanly.')]),
                    usage_metadata=_usage_meta(prompt_tok=300, out_tok=60, cached_tok=100),
                )

        with patch.object(OdooByokGemini, 'generate_content_async', new=_fake_gemini_gen):
            events = self._run_stream(
                sess.id,
                message='List two partners',
                active_res_model='res.partner',
                active_res_id=self.partner.id,
            )

        ev_names = [name for name, _ in events]
        self.assertIn('start', ev_names)
        self.assertIn('thought', ev_names)
        self.assertIn('tool_start', ev_names)
        self.assertIn('tool_result', ev_names)
        self.assertIn('done', ev_names)

        # Streaming partial tokens emitted cleanly without duplicating consolidated text
        token_text = ''.join(payload.get('text', '') for name, payload in events if name == 'token')
        self.assertEqual(token_text, 'Found partners cleanly.')

        # System instruction includes SOUL.md, AGENTS.md, and Viewing record snapshot
        sys_inst = str(captured_requests[0].config.system_instruction)
        self.assertIn('ADK Analyst Soul', sys_inst)
        self.assertIn('AGENTS.md', sys_inst)
        self.assertIn('ADK Test Partner Ltd', sys_inst)

        # Usage logs & message pill populated (500 input = 200+300, 100 output = 40+60, 15 thought)
        done_payload = [p for n, p in events if n == 'done'][-1]
        self.assertEqual(done_payload['usage']['input_tokens'], 500)
        self.assertEqual(done_payload['usage']['output_tokens'], 100)
        self.assertEqual(done_payload['usage']['thought_tokens'], 15)
        self.assertGreater(done_payload['cost_usd'], 0.0)

        usage_logs = self.env['ai.usage.log'].search([('session_id', '=', sess.id)])
        self.assertEqual(len(usage_logs), 2)
        self.assertEqual(sum(usage_logs.mapped('total_tokens')), 615)

    def test_04_adk_needs_you_approval_callback_pause_and_grant(self):
        sess = self.env['ai.agent.session'].with_user(self.human_user).create({
            'name': 'ADK Needs You Chat',
            'user_id': self.human_user.id,
            'agent_id': self.adk_agent.id,
            'adapter_code': 'adk',
        })
        orig_email = self.partner.email

        async def _fake_call_high_impact(model_self, llm_request, stream=False):
            yield LlmResponse(
                partial=False,
                model_version='gemini-4-hydrogen',
                content=types.Content(
                    role='model',
                    parts=[types.Part(function_call=types.FunctionCall(
                        id='call_risky_1',
                        name=self.high_impact_skill.code,
                        args={'partner_id': self.partner.id, 'email': 'approved_adk@example.com'},
                    ))],
                ),
                usage_metadata=_usage_meta(prompt_tok=120, out_tok=25),
            )

        with patch.object(OdooByokGemini, 'generate_content_async', new=_fake_call_high_impact):
            events = self._run_stream(sess.id, message='Update partner email')

        ev_names = [n for n, _ in events]
        self.assertIn('approval_required', ev_names)
        done_payload = [p for n, p in events if n == 'done'][-1]
        self.assertTrue(done_payload.get('paused_for_approval'))
        # Partner NOT mutated while paused
        self.partner.invalidate_recordset()
        self.assertEqual(self.partner.email, orig_email)

        app_rec = self.env['ai.agent.approval'].search([('session_id', '=', sess.id)], limit=1)
        self.assertTrue(app_rec)
        self.assertEqual(app_rec.status, 'pending')

        # Approve for this session -> executes immediately + grants future calls in session
        self.env['ai.workspace.adapter'].with_user(self.human_user).resolve_request(
            app_rec.id, decision='session'
        )
        self.partner.invalidate_recordset()
        self.assertEqual(self.partner.email, 'approved_adk@example.com')

        # Next call to same risky skill in same session bypasses pause via session grant
        turn_idx = {'n': 0}

        async def _fake_granted_call(model_self, llm_request, stream=False):
            turn_idx['n'] += 1
            if turn_idx['n'] == 1:
                yield LlmResponse(
                    partial=False,
                    model_version='gemini-4-hydrogen',
                    content=types.Content(
                        role='model',
                        parts=[types.Part(function_call=types.FunctionCall(
                            id='call_risky_2',
                            name=self.high_impact_skill.code,
                            args={'partner_id': self.partner.id, 'email': 'second_adk@example.com'},
                        ))],
                    ),
                    usage_metadata=_usage_meta(prompt_tok=100, out_tok=20),
                )
            else:
                yield LlmResponse(
                    partial=False,
                    model_version='gemini-4-hydrogen',
                    content=types.Content(role='model', parts=[types.Part(text='Updated email again.')]),
                    usage_metadata=_usage_meta(prompt_tok=120, out_tok=15),
                )

        with patch.object(OdooByokGemini, 'generate_content_async', new=_fake_granted_call):
            events2 = self._run_stream(sess.id, message='Update email to second_adk@example.com')

        self.assertNotIn('approval_required', [n for n, _ in events2])
        self.partner.invalidate_recordset()
        self.assertEqual(self.partner.email, 'second_adk@example.com')

    def test_05_adk_sequential_multi_agent_heterogeneous_models(self):
        sub_gemini = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Research SubAgent',
            'login': 'adk_sub_research',
            'is_ai_agent': True,
            'agent_runtime': 'adk',
            'agent_provider_id': self.gemini_provider.id,
            'agent_soul': '# Researcher\nGather raw facts concisely.',
        })
        sub_ollama = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Writer SubAgent',
            'login': 'adk_sub_writer',
            'is_ai_agent': True,
            'agent_runtime': 'adk',
            'agent_provider_id': self.ollama_cloud_provider.id,
            'agent_soul': '# Executive Writer\nSummarize findings clearly.',
        })
        pipeline_bot = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Pipeline Coordinator',
            'login': 'adk_pipeline_coord',
            'is_ai_agent': True,
            'agent_runtime': 'adk',
            'adk_workflow_mode': 'sequential',
            'agent_provider_id': self.gemini_provider.id,
            'adk_sub_agent_ids': [(6, 0, [sub_gemini.id, sub_ollama.id])],
        })

        sess = self.env['ai.agent.session'].with_user(self.human_user).create({
            'name': 'ADK Sequential Pipeline Chat',
            'user_id': self.human_user.id,
            'agent_id': pipeline_bot.id,
            'adapter_code': 'adk',
        })

        async def _fake_gemini_step(model_self, llm_request, stream=False):
            yield LlmResponse(
                partial=False,
                model_version='gemini-4-hydrogen',
                content=types.Content(role='model', parts=[types.Part(text='Research facts ready.')]),
                usage_metadata=_usage_meta(prompt_tok=150, out_tok=30),
            )

        async def _fake_litellm_step(model_self, llm_request, stream=False):
            yield LlmResponse(
                partial=False,
                model_version='gemma4:31b',
                content=types.Content(role='model', parts=[types.Part(text='Executive summary complete.')]),
                usage_metadata=_usage_meta(prompt_tok=250, out_tok=50),
            )

        with patch.object(OdooByokGemini, 'generate_content_async', new=_fake_gemini_step), \
             patch.object(LiteLlm, 'generate_content_async', new=_fake_litellm_step):
            events = self._run_stream(sess.id, message='Run research and summarize')

        tokens = ''.join(p.get('text', '') for n, p in events if n == 'token')
        self.assertIn('Research facts ready.', tokens)
        self.assertIn('Executive summary complete.', tokens)

        logs = self.env['ai.usage.log'].search([('session_id', '=', sess.id)], order='id asc')
        self.assertEqual(len(logs), 2)
        self.assertEqual(logs.mapped('model_name'), ['gemini-4-hydrogen', 'gemma4:31b'])
        self.assertEqual(logs[0].billing_mode, 'per_token')
        self.assertEqual(logs[1].billing_mode, 'subscription')
