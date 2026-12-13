# -*- coding: utf-8 -*-
import base64
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


def _ns(**kwargs):
    return SimpleNamespace(**kwargs)


@tagged('post_install', '-at_install', 'ansis_ai_gemini')
class TestGeminiProvider(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        group_user = cls.env.ref('ansis_ai_base.group_ai_agent_user')
        cls.user_a = cls.env['res.users'].create({
            'name': 'Gemini User A',
            'login': 'gemini_user_a',
            'email': 'a@example.com',
            'groups_id': [(6, 0, [group_user.id])],
        })
        cls.user_b = cls.env['res.users'].create({
            'name': 'Gemini User B',
            'login': 'gemini_user_b',
            'email': 'b@example.com',
            'groups_id': [(6, 0, [group_user.id])],
        })
        cls.provider = cls.env['llm.provider'].create({
            'name': 'Test Gemini Provider',
            'provider_type': 'gemini',
            'chat_model': 'gemini-4-hydrogen',
            'embedding_model': 'gemini-embedding-2',
            'gemini_store_interactions': False,
            'gemini_enable_search': False,
            'allow_company_fallback': True,
        })

    def test_01_byok_encryption_and_owner_isolation(self):
        raw_secret = 'AIzaSyTestSecretKey987654321'
        key_a = self.env['ai.user.api.key'].with_user(self.user_a).set_user_key(raw_secret, user=self.user_a)
        self.assertTrue(key_a.encrypted_key)
        self.assertNotIn(raw_secret, key_a.encrypted_key)
        self.assertEqual(key_a.key_masked, 'AIza••••4321')
        self.assertEqual(key_a.get_decrypted_key(), raw_secret)

        # Strict owner-only ir.rule: User B cannot read User A's key record
        found_by_b = self.env['ai.user.api.key'].with_user(self.user_b).search([('id', '=', key_a.id)])
        self.assertFalse(found_by_b)

    def test_02_key_resolution_precedence(self):
        # 1. No user key & no company fallback -> UserError
        with self.assertRaises(UserError):
            self.provider.resolve_api_key(user=self.user_a)

        # 2. Set company fallback key
        self.provider.write({'fallback_api_key_input': 'AIzaCompanyFallback0001'})
        self.assertEqual(self.provider.resolve_api_key(user=self.user_a), 'AIzaCompanyFallback0001')

        # 3. User A sets personal BYOK -> overrides company fallback
        self.env['ai.user.api.key'].set_user_key('AIzaUserPersonalKey9999', user=self.user_a)
        self.assertEqual(self.provider.resolve_api_key(user=self.user_a), 'AIzaUserPersonalKey9999')
        self.assertEqual(self.provider.resolve_api_key(user=self.user_b), 'AIzaCompanyFallback0001')

        # 4. Disabling allow_company_fallback blocks User B
        self.provider.write({'allow_company_fallback': False})
        with self.assertRaises(UserError):
            self.provider.resolve_api_key(user=self.user_b)

    def test_03_payload_stateless_vs_stored_and_multimodal(self):
        att = self.env['ir.attachment'].create({
            'name': 'invoice.pdf',
            'datas': base64.b64encode(b'%PDF-1.4 fake pdf bytes'),
            'mimetype': 'application/pdf',
        })
        messages = [
            {'role': 'system', 'content': 'You are an ERP assistant.'},
            {'role': 'user', 'content': 'Hi'},
            {'role': 'assistant', 'content': 'Hello!'},
            {'role': 'user', 'content': 'Analyze this invoice'},
        ]
        tools = [{
            'type': 'function',
            'function': {
                'name': 'odoo_search_read',
                'description': 'Search Odoo',
                'parameters': {'type': 'object', 'properties': {'model': {'type': 'string'}}},
            },
        }]

        # Stateless (default store=False)
        req_stateless = self.provider._build_gemini_request_kwargs(
            messages=messages,
            tools=tools,
            attachments=att,
            enable_web_search=True,
            previous_interaction_id='inter_prev_1',
        )
        self.assertFalse(req_stateless['store'])
        self.assertNotIn('previous_interaction_id', req_stateless)
        self.assertEqual(req_stateless['model'], 'gemini-4-hydrogen')
        self.assertEqual(req_stateless['system_instruction'], 'You are an ERP assistant.')
        self.assertEqual(len(req_stateless['input']), 3)
        self.assertEqual(req_stateless['input'][-1]['content'][1]['type'], 'document')
        self.assertTrue(any(t['type'] == 'google_search' for t in req_stateless['tools']))

        # Stateful opt-in (store=True)
        self.provider.write({'gemini_store_interactions': True})
        req_stored = self.provider._build_gemini_request_kwargs(
            messages=messages,
            tools=tools,
            previous_interaction_id='inter_prev_1',
        )
        self.assertTrue(req_stored['store'])
        self.assertEqual(req_stored['previous_interaction_id'], 'inter_prev_1')
        self.assertEqual(len(req_stored['input']), 1)
        self.assertEqual(req_stored['input'][0]['type'], 'user_input')

    def test_04_streaming_deltas_and_embeddings_mocked(self):
        self.env['ai.user.api.key'].set_user_key('AIzaMockKey1234', user=self.user_a)

        fake_events = [
            _ns(event_type='interaction.created', interaction=_ns(id='int_abc')),
            _ns(event_type='step.start', index=0, step=_ns(type='thought')),
            _ns(
                event_type='step.delta',
                index=0,
                delta=_ns(type='thought_summary', content=_ns(text='Checking records...')),
            ),
            _ns(event_type='step.stop', index=0),
            _ns(event_type='step.start', index=1, step=_ns(type='model_output')),
            _ns(event_type='step.delta', index=1, delta=_ns(type='text', text='Hello ')),
            _ns(event_type='step.delta', index=1, delta=_ns(type='text', text='Odoo!')),
            _ns(
                event_type='step.delta',
                index=1,
                delta=_ns(type='text_annotation_delta', annotations=[_ns(title='Odoo Docs', url='https://odoo.com')]),
            ),
            _ns(event_type='step.stop', index=1),
            _ns(
                event_type='interaction.completed',
                interaction=_ns(
                    id='int_abc',
                    steps=[],
                    usage=_ns(total_input_tokens=10, total_output_tokens=5, total_thought_tokens=3, total_tokens=18),
                ),
            ),
        ]
        mock_client = MagicMock()
        mock_client.interactions.create.return_value = iter(fake_events)
        mock_client.models.embed_content.return_value = _ns(embeddings=[_ns(values=[0.1, 0.2, 0.3])])

        with patch.object(type(self.provider), '_get_genai_client', return_value=mock_client):
            events = list(self.provider.chat_completion_stream(
                messages=[{'role': 'user', 'content': 'Hello'}],
                human_user=self.user_a,
            ))
            types = [e['type'] for e in events]
            self.assertIn('thought', types)
            self.assertEqual(types.count('token'), 2)
            self.assertIn('citation', types)
            done_ev = [e for e in events if e['type'] == 'done'][0]
            self.assertEqual(done_ev['content'], 'Hello Odoo!')
            self.assertEqual(done_ev['thought'], 'Checking records...')
            self.assertEqual(done_ev['interaction_id'], 'int_abc')

            vec = self.provider.with_user(self.user_a).generate_embedding('test query')
            self.assertEqual(vec, [0.1, 0.2, 0.3])
            embed_call_kwargs = mock_client.models.embed_content.call_args.kwargs
            self.assertEqual(embed_call_kwargs.get('config'), {'output_dimensionality': 1536})

        log = self.env['ai.usage.log'].record_usage(
            user_id=self.user_a.id,
            model_name='gemini-4-hydrogen',
            input_tokens=1000,
            output_tokens=500,
        )
        self.assertEqual(log.total_tokens, 1500)
        self.assertGreater(log.estimated_cost_usd, 0.0)
