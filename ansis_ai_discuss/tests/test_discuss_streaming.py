# -*- coding: utf-8 -*-
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from odoo.addons.mail.tools.discuss import Store
from odoo.tests.common import TransactionCase, tagged
from odoo.addons.ansis_ai_discuss.models.ai_discuss_runner import (
    get_or_open_dm_channel,
    render_discuss_markdown,
    run_discuss_turn_with_runner,
)


def _ns(**kwargs):
    return SimpleNamespace(**kwargs)


@tagged('post_install', '-at_install', 'ansis_ai_discuss')
class TestDiscussStreaming(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        group_user = cls.env.ref('ansis_ai_base.group_ai_agent_user')
        cls.human_user = cls.env['res.users'].create({
            'name': 'Discuss Tester',
            'login': 'discuss_tester',
            'email': 'discuss_tester@example.com',
            'groups_id': [(6, 0, [group_user.id])],
        })
        cls.provider = cls.env['llm.provider'].create({
            'name': 'Discuss Mock Gemini',
            'provider_type': 'gemini',
            'chat_model': 'gemini-4-hydrogen',
            'sequence': 1,
            'active': True,
        })
        cls.skill_confirm = cls.env['ai.skill'].create({
            'name': 'Mock Audited Action',
            'code': 'test_discuss_audited_action',
            'category': 'system',
            'description': 'Test audited action for Discuss inline approval.',
            'skill_type': 'safe_eval',
            'code_snippet': 'result = {"executed": True, "item": args.get("item", "ok")}',
            'input_schema': '{"type": "object", "properties": {"item": {"type": "string"}}}',
            'approval_required': True,
            'active': True,
        })
        cls.agent = cls.env['res.users'].create({
            'name': 'Discuss Test Bot',
            'login': 'discuss_test_bot',
            'email': 'discuss_bot@example.com',
            'is_ai_agent': True,
            'agent_provider_id': cls.provider.id,
            'agent_skill_ids': [(6, 0, [cls.skill_confirm.id])],
        })
        cls.env['ai.user.api.key'].set_user_key(
            'AIzaDiscussMockKey9999',
            user=cls.human_user,
            provider_type='gemini',
        )

    def _with_env(self):
        def _runner(fn):
            return fn(self.env(user=self.human_user))
        return _runner

    def test_01_open_discuss_chat_action_and_config_menu(self):
        act = self.agent.with_user(self.human_user).action_open_discuss_chat()
        self.assertEqual(act['type'], 'ir.actions.client')
        self.assertEqual(act['tag'], 'mail.action_discuss')
        self.assertTrue(act['params']['active_id'].startswith('discuss.channel_'))
        self.assertEqual(act['context']['active_id'], act['params']['active_id'])

        channel_id = int(act['params']['active_id'].split('_')[-1])
        channel = self.env['discuss.channel'].browse(channel_id)
        self.assertEqual(channel.channel_type, 'chat')

        # Second call reuses the exact same DM channel and active session
        act_again = self.agent.with_user(self.human_user).action_open_discuss_chat()
        self.assertEqual(act_again['params']['active_id'], act['params']['active_id'])

        # Configuration-first menu & full res.users form view binding check
        menu_agents = self.env.ref('ansis_ai_base.menu_ai_virtual_agents')
        menu_root = self.env.ref('ansis_ai_base.menu_ai_root')
        self.assertEqual(menu_agents.parent_id, menu_root)
        action_agents = self.env.ref('ansis_ai_base.action_ai_virtual_agents')
        views_by_mode = {v.view_mode: v.view_id for v in action_agents.view_ids}
        self.assertEqual(views_by_mode.get('list'), self.env.ref('ansis_ai_base.view_users_list_ai_agent'))
        self.assertEqual(views_by_mode.get('form'), self.env.ref('base.view_users_form'))

    def test_02_discuss_dm_hook_and_streaming_markdown(self):
        channel, session = get_or_open_dm_channel(self.env, self.human_user, self.agent)

        user_msg = channel.with_user(self.human_user).with_context(
            no_discuss_async_spawn=True,
        ).message_post(
            body="Summarize today's markdown formatting.",
            message_type='comment',
            subtype_xmlid='mail.mt_comment',
        )
        self.assertTrue(user_msg)

        placeholder = self.env['mail.message'].sudo().search([
            ('model', '=', 'discuss.channel'),
            ('res_id', '=', channel.id),
            ('ai_session_id', '=', session.id),
        ], order='id desc', limit=1)
        self.assertTrue(placeholder)
        self.assertTrue(placeholder.is_ai_agent_reply)

        fake_events = [
            _ns(event_type='interaction.created', interaction=_ns(id='inter_discuss_1')),
            _ns(event_type='step.start', index=0, step=_ns(type='model_output')),
            _ns(event_type='step.delta', index=0, delta=_ns(type='text', text="**Hello** from Discuss!")),
            _ns(event_type='step.delta', index=0, delta=_ns(type='text', text="\n- Bullet **one**")),
            _ns(event_type='step.stop', index=0),
            _ns(event_type='interaction.completed', interaction=_ns(
                id='inter_discuss_1',
                steps=[],
                usage=_ns(total_input_tokens=12, total_output_tokens=8, total_thought_tokens=0, total_tokens=20),
            )),
        ]
        mock_client = MagicMock()
        mock_client.interactions.create.return_value = iter(fake_events)

        with patch.object(type(self.provider), '_get_genai_client', return_value=mock_client):
            msg_id = run_discuss_turn_with_runner(
                with_env=self._with_env(),
                channel_id=channel.id,
                session_id=session.id,
                human_uid=self.human_user.id,
                agent_user_id=self.agent.id,
                prompt_text="Summarize today's markdown formatting.",
                placeholder_msg_id=placeholder.id,
                resume_only=False,
            )

        self.assertEqual(msg_id, placeholder.id)
        placeholder.invalidate_recordset()
        self.assertIn("<strong>Hello</strong>", placeholder.body)
        self.assertIn("<li>Bullet <strong>one</strong></li>", placeholder.body)

        usage_logs = self.env['ai.usage.log'].sudo().search([
            ('session_id', '=', session.id),
        ])
        self.assertTrue(usage_logs)

    def test_03_discuss_inline_approval_store_and_resume(self):
        channel, session = get_or_open_dm_channel(self.env, self.human_user, self.agent)

        step1_events = [
            _ns(event_type='interaction.created', interaction=_ns(id='inter_app_1')),
            _ns(event_type='step.start', index=0, step=_ns(
                type='function_call',
                id='fc_discuss_1',
                name='test_discuss_audited_action',
                arguments={'item': 'SO-100'},
            )),
            _ns(event_type='step.stop', index=0),
            _ns(event_type='interaction.completed', interaction=_ns(
                id='inter_app_1',
                steps=[],
                usage=_ns(total_input_tokens=15, total_output_tokens=6, total_thought_tokens=0, total_tokens=21),
            )),
        ]
        step2_events = [
            _ns(event_type='interaction.created', interaction=_ns(id='inter_app_2')),
            _ns(event_type='step.start', index=0, step=_ns(type='model_output')),
            _ns(event_type='step.delta', index=0, delta=_ns(type='text', text="Audited action finished cleanly.")),
            _ns(event_type='step.stop', index=0),
            _ns(event_type='interaction.completed', interaction=_ns(
                id='inter_app_2',
                steps=[],
                usage=_ns(total_input_tokens=20, total_output_tokens=9, total_thought_tokens=0, total_tokens=29),
            )),
        ]

        mock_client = MagicMock()
        mock_client.interactions.create.side_effect = [
            iter(step1_events),
            iter(step2_events),
        ]

        with patch.object(type(self.provider), '_get_genai_client', return_value=mock_client):
            bot_msg_id = run_discuss_turn_with_runner(
                with_env=self._with_env(),
                channel_id=channel.id,
                session_id=session.id,
                human_uid=self.human_user.id,
                agent_user_id=self.agent.id,
                prompt_text="Run the audited action on SO-100.",
                resume_only=False,
            )

            bot_msg = self.env['mail.message'].sudo().browse(bot_msg_id)
            self.assertTrue(bot_msg.ai_approval_id)
            self.assertEqual(bot_msg.ai_approval_id.status, 'pending')

            # Verify Store serialization exposes inline Needs You payload for Discuss OWL component
            store = Store()
            bot_msg._to_store(store)
            store_data = store.get_result()
            serialized_msgs = store_data.get('mail.message') or []
            matched = [m for m in serialized_msgs if m.get('id') == bot_msg.id]
            self.assertTrue(matched)
            self.assertEqual(matched[0]['ai_approval']['id'], bot_msg.ai_approval_id.id)
            self.assertEqual(matched[0]['ai_approval']['status'], 'pending')

            # Resolve approval & resume in Discuss
            resolved = self.env['ai.workspace.adapter'].with_user(self.human_user).resolve_request(
                bot_msg.ai_approval_id.id,
                decision='once',
            )
            self.assertEqual(resolved['status'], 'approved')

            resume_msg_id = run_discuss_turn_with_runner(
                with_env=self._with_env(),
                channel_id=channel.id,
                session_id=session.id,
                human_uid=self.human_user.id,
                agent_user_id=self.agent.id,
                prompt_text="",
                resume_only=True,
            )

        resumed_msg = self.env['mail.message'].sudo().browse(resume_msg_id)
        self.assertIn("Audited action finished cleanly.", resumed_msg.body)
        self.assertTrue(str(render_discuss_markdown("**ok**")).startswith('<p'))
