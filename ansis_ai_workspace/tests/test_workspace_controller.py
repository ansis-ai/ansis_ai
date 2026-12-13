# -*- coding: utf-8 -*-
import json
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from odoo.tests.common import HttpCase, TransactionCase, tagged
from odoo.addons.ansis_ai_workspace.controllers.workspace_controller import _stream_turn_events


def _ns(**kwargs):
    return SimpleNamespace(**kwargs)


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


@tagged('post_install', '-at_install', 'ansis_ai_workspace')
class TestWorkspaceLogic(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        group_user = cls.env.ref('ansis_ai_base.group_ai_agent_user')
        group_partner_mgr = cls.env.ref('base.group_partner_manager')
        cls.human_user = cls.env['res.users'].create({
            'name': 'Workspace Tester',
            'login': 'ws_tester',
            'email': 'ws@example.com',
            'groups_id': [(6, 0, [group_user.id, group_partner_mgr.id])],
        })
        cls.restricted_user = cls.env['res.users'].create({
            'name': 'Restricted Tester',
            'login': 'ws_restricted',
            'email': 'restricted@example.com',
            'groups_id': [(6, 0, [group_user.id])],
        })
        cls.partner = cls.env['res.partner'].create({'name': 'Acme Demo Partner', 'email': 'acme@example.com'})
        cls.agent = cls.env.ref('ansis_ai_workspace.user_ai_workspace_assistant')
        cls.provider = cls.env['llm.provider'].create({
            'name': 'Workspace Mock Gemini',
            'provider_type': 'gemini',
            'chat_model': 'gemini-4-hydrogen',
            'sequence': 1,
            'active': True,
        })
        cls.agent.sudo().write({'agent_provider_id': cls.provider.id})
        cls.env['ai.user.api.key'].set_user_key('AIzaWorkspaceSecretKey7777', user=cls.human_user)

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

    def test_01_tiered_skills_and_session_grant_scopes(self):
        sess = self.env['ai.agent.session'].with_user(self.human_user).create({
            'name': 'Approval Scope Chat',
            'user_id': self.human_user.id,
            'agent_id': self.agent.id,
        })
        other_sess = self.env['ai.agent.session'].with_user(self.human_user).create({
            'name': 'Second Chat',
            'user_id': self.human_user.id,
            'agent_id': self.agent.id,
        })

        # Read-only skill runs immediately without approval
        read_skill = self.env.ref('ansis_ai_base.skill_record_summary')
        read_res = read_skill.execute(
            {'model': 'res.partner', 'id': self.partner.id},
            human_user=self.human_user,
            agent_user=self.agent,
            session=sess,
        )
        self.assertTrue(read_res.get('success'))
        self.assertEqual(read_res['result']['model'], 'res.partner')

        # Write skill pauses for approval
        write_skill = self.env.ref('ansis_ai_base.skill_write_record')
        res1 = write_skill.with_context(current_tool_call_id='tc_1').execute(
            {'model': 'res.partner', 'id': self.partner.id, 'values': {'phone': '111-2222'}},
            human_user=self.human_user,
            agent_user=self.agent,
            session=sess,
        )
        self.assertTrue(res1.get('approval_required'))
        app1 = self.env['ai.agent.approval'].browse(res1['approval_id'])

        # Allow once -> mutates partner, next call STILL asks approval
        app1.with_user(self.human_user).action_approve_with_scope(scope='once')
        self.assertEqual(self.partner.phone, '111-2222')
        self.assertEqual(app1.decision_scope, 'once')

        res2 = write_skill.with_context(current_tool_call_id='tc_2').execute(
            {'model': 'res.partner', 'id': self.partner.id, 'values': {'phone': '333-4444'}},
            human_user=self.human_user,
            agent_user=self.agent,
            session=sess,
        )
        self.assertTrue(res2.get('approval_required'))
        app2 = self.env['ai.agent.approval'].browse(res2['approval_id'])

        # Allow for this chat -> grants skill for `sess` ONLY
        app2.with_user(self.human_user).action_approve_with_scope(scope='session')
        self.assertEqual(self.partner.phone, '333-4444')
        self.assertEqual(app2.decision_scope, 'session')

        # Subsequent call in SAME session runs without approval
        res3 = write_skill.with_context(current_tool_call_id='tc_3').execute(
            {'model': 'res.partner', 'id': self.partner.id, 'values': {'phone': '555-6666'}},
            human_user=self.human_user,
            agent_user=self.agent,
            session=sess,
        )
        self.assertTrue(res3.get('success'))
        self.assertEqual(self.partner.phone, '555-6666')

        # Different session STILL requires approval
        res_other = write_skill.execute(
            {'model': 'res.partner', 'id': self.partner.id, 'values': {'phone': '999-0000'}},
            human_user=self.human_user,
            agent_user=self.agent,
            session=other_sess,
        )
        self.assertTrue(res_other.get('approval_required'))

        # Deny leaves record untouched
        app_deny = self.env['ai.agent.approval'].browse(res_other['approval_id'])
        app_deny.with_user(self.human_user).action_reject()
        self.assertEqual(app_deny.status, 'rejected')
        self.assertEqual(app_deny.decision_scope, 'denied')
        self.assertEqual(self.partner.phone, '555-6666')

        # Restricted user (without base.group_partner_manager) cannot mutate res.partner even with bypass_approval
        restricted_res = write_skill.with_context(bypass_approval=True).execute(
            {'model': 'res.partner', 'id': self.partner.id, 'values': {'phone': '000-0000'}},
            human_user=self.restricted_user,
            agent_user=self.agent,
        )
        self.assertFalse(restricted_res.get('success'))
        self.assertEqual(self.partner.phone, '555-6666')

    def test_02_streaming_tool_loop_approval_pause_and_resume(self):
        sess = self.env['ai.agent.session'].with_user(self.human_user).create({
            'name': 'Chat with Odoo Assistant',
            'user_id': self.human_user.id,
            'agent_id': self.agent.id,
        })

        # Step 1: Gemini invokes read skill; Step 2: Gemini invokes write skill (pauses); Step 3 (on resume): final answer
        turn1_step1 = [
            _ns(event_type='interaction.created', interaction=_ns(id='i1')),
            _ns(event_type='step.start', index=0, step=_ns(
                type='function_call',
                id='fc_read_1',
                name='odoo_record_summary',
                arguments={'model': 'res.partner', 'id': self.partner.id},
            )),
            _ns(event_type='step.stop', index=0),
            _ns(event_type='interaction.completed', interaction=_ns(
                id='i1', steps=[], usage=_ns(total_input_tokens=20, total_output_tokens=10, total_thought_tokens=0, total_tokens=30),
            )),
        ]
        turn1_step2 = [
            _ns(event_type='interaction.created', interaction=_ns(id='i2')),
            _ns(event_type='step.start', index=0, step=_ns(
                type='function_call',
                id='fc_write_1',
                name='odoo_write_record',
                arguments={'model': 'res.partner', 'id': self.partner.id, 'values': {'comment': 'Updated by AI'}},
            )),
            _ns(event_type='step.stop', index=0),
            _ns(event_type='interaction.completed', interaction=_ns(
                id='i2', steps=[], usage=_ns(total_input_tokens=25, total_output_tokens=10, total_thought_tokens=0, total_tokens=35),
            )),
        ]
        resume_step = [
            _ns(event_type='interaction.created', interaction=_ns(id='i3')),
            _ns(event_type='step.start', index=0, step=_ns(type='model_output')),
            _ns(event_type='step.delta', index=0, delta=_ns(type='text', text='Done! Partner updated.')),
            _ns(event_type='step.stop', index=0),
            _ns(event_type='interaction.completed', interaction=_ns(
                id='i3', steps=[], usage=_ns(total_input_tokens=30, total_output_tokens=8, total_thought_tokens=0, total_tokens=38),
            )),
        ]

        mock_client = MagicMock()
        mock_client.interactions.create.side_effect = [iter(turn1_step1), iter(turn1_step2), iter(resume_step)]

        with patch.object(type(self.provider), '_get_genai_client', return_value=mock_client):
            events = self._run_stream(
                session_id=sess.id,
                message='Update this partner note',
                active_res_model='res.partner',
                active_res_id=self.partner.id,
            )
            ev_names = [e[0] for e in events]
            self.assertIn('tool_result', ev_names)
            self.assertIn('approval_required', ev_names)
            app_payload = [e[1]['approval'] for e in events if e[0] == 'approval_required'][0]
            self.assertEqual(app_payload['status'], 'pending')

            # Approve & resume
            self.env['ai.workspace.adapter'].with_user(self.human_user).resolve_request(
                approval_id=app_payload['id'],
                decision='once',
            )
            self.assertIn('Updated by AI', self.partner.comment or '')

            resumed_events = self._run_stream(session_id=sess.id, resume_only=True)
            tokens = ''.join(e[1]['text'] for e in resumed_events if e[0] == 'token')
            self.assertEqual(tokens, 'Done! Partner updated.')
            done_ev = [e[1] for e in resumed_events if e[0] == 'done'][0]
            self.assertGreater(done_ev['cost_usd'], 0.0)
            final_msg = self.env['ai.agent.message'].browse(done_ev['message_id'])
            self.assertGreater(final_msg.input_tokens, 0)
            self.assertGreater(final_msg.output_tokens, 0)
            self.assertGreater(final_msg.estimated_cost_usd, 0.0)
            sess.invalidate_recordset()
            self.assertGreater(sess.total_tokens_used, 0)
            self.assertGreater(sess.total_cost_usd, 0.0)


@tagged('post_install', '-at_install', 'ansis_ai_workspace')
class TestWorkspaceHttp(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        group_user = cls.env.ref('ansis_ai_base.group_ai_agent_user')
        cls.ws_user = cls.env['res.users'].create({
            'name': 'HTTP Workspace User',
            'login': 'http_ws_user',
            'password': 'http_ws_user',
            'email': 'httpws@example.com',
            'groups_id': [(6, 0, [group_user.id])],
        })
        cls.env['ai.user.api.key'].set_user_key('AIzaTopSecretHttpKey5678', user=cls.ws_user)

    def _jsonrpc(self, path, params=None):
        resp = self.url_open(
            path,
            data=json.dumps({'jsonrpc': '2.0', 'method': 'call', 'params': params or {}, 'id': 1}),
            headers={'Content-Type': 'application/json'},
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertNotIn('error', body, f"JSON-RPC error: {body}")
        return body['result']

    def test_01_bootstrap_and_byok_never_leak_secret(self):
        self.authenticate('http_ws_user', 'http_ws_user')
        boot = self._jsonrpc('/ansis_ai/workspace/bootstrap')
        raw_dump = json.dumps(boot)
        self.assertNotIn('AIzaTopSecretHttpKey5678', raw_dump)
        self.assertTrue(boot['byok']['has_user_key'])
        self.assertEqual(boot['byok']['key_masked'], 'AIza••••5678')
        self.assertTrue(len(boot['bots']) >= 1)

        sess = self._jsonrpc('/ansis_ai/workspace/session/create', {'title': 'HTTP Test Chat'})
        self.assertEqual(sess['name'], 'HTTP Test Chat')

        updated = self._jsonrpc('/ansis_ai/workspace/session/update', {
            'session_id': sess['id'],
            'pinned': True,
            'enable_web_search': True,
        })
        self.assertTrue(updated['pinned'])
        self.assertTrue(updated['enable_web_search'])

        interrupt_res = self._jsonrpc('/ansis_ai/workspace/interrupt', {'session_id': sess['id']})
        self.assertTrue(interrupt_res['ok'])

        byok_cleared = self._jsonrpc('/ansis_ai/workspace/byok', {'action': 'clear'})
        self.assertFalse(byok_cleared['has_user_key'])

        # Multi-provider BYOK (Ollama Cloud) + persona endpoint never leak secret
        byok_ollama = self._jsonrpc('/ansis_ai/workspace/byok', {
            'action': 'save',
            'provider_type': 'ollama',
            'api_key': 'ollama_http_secret_8888',
        })
        self.assertTrue(byok_ollama['has_user_key'])
        self.assertEqual(byok_ollama['key_masked'], 'olla••••8888')
        self.assertNotIn('ollama_http_secret_8888', json.dumps(byok_ollama))

        persona = self._jsonrpc('/ansis_ai/workspace/bot/persona', {'agent_id': boot['bots'][0]['id']})
        self.assertIn('identity', persona)
        self.assertEqual(persona['identity']['name'], boot['bots'][0]['name'])
        self.assertIn('soul_md', persona)
        self.assertIn('agents_md', persona)
        self.assertIn('reference_md', persona)
        self.assertIsInstance(persona['skills'], list)

        # Self-service USER.md profile endpoint
        prof_init = self._jsonrpc('/ansis_ai/workspace/user/profile', {})
        self.assertEqual(prof_init['user_id'], self.ws_user.id)
        prof_saved = self._jsonrpc('/ansis_ai/workspace/user/profile', {
            'save': True,
            'preferred_language': 'en_SG',
            'user_markdown': '# User Profile\n- **Currency**: SGD\n- **Style**: Bullet points first.',
        })
        self.assertEqual(prof_saved['preferred_language'], 'en_SG')
        self.assertIn('Currency**: SGD', prof_saved['user_markdown'])
