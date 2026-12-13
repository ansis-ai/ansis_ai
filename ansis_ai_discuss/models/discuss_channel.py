# -*- coding: utf-8 -*-
import logging
import re

from markupsafe import Markup

from odoo import models

from .ai_discuss_runner import run_discuss_turn_async

_logger = logging.getLogger(__name__)
_TAG_RE = re.compile(r'<.*?>')


class DiscussChannel(models.Model):
    _inherit = 'discuss.channel'

    def _message_post_after_hook(self, message, msg_vals):
        """
        Intercept 1:1 DMs and group/channel @mentions directed to active AI Virtual Agents
        and stream replies directly into the Discuss thread via the shared agent engine.
        """
        res = super()._message_post_after_hook(message, msg_vals)
        if not self.env.context.get('skip_discuss_ai_thread'):
            self._check_and_trigger_ai_agent(message, msg_vals)
        return res

    def _check_and_trigger_ai_agent(self, message, msg_vals):
        author_partner = message.author_id
        if not author_partner:
            return

        author_user = self.env['res.users'].sudo().search([('partner_id', '=', author_partner.id)], limit=1)
        if author_user and author_user.is_ai_agent:
            return

        clean_text = self._strip_html_tags(message.body or '').strip()
        attachment_ids = message.attachment_ids.ids if message.attachment_ids else []
        if not clean_text and not attachment_ids:
            return

        target_agent = None

        # 1. Direct 1:1 DM chat with an active AI Virtual Agent
        if self.channel_type == 'chat':
            for partner in self.channel_member_ids.mapped('partner_id'):
                if partner.id != author_partner.id:
                    agent_user = self.env['res.users'].sudo().search([
                        ('partner_id', '=', partner.id),
                        ('is_ai_agent', '=', True),
                        ('active', '=', True),
                    ], limit=1)
                    if agent_user:
                        target_agent = agent_user
                        break

        # 2. Explicit @mention of an active AI Virtual Agent in group/public channels
        if not target_agent and message.partner_ids:
            for partner in message.partner_ids:
                agent_user = self.env['res.users'].sudo().search([
                    ('partner_id', '=', partner.id),
                    ('is_ai_agent', '=', True),
                    ('active', '=', True),
                ], limit=1)
                if agent_user:
                    target_agent = agent_user
                    break

        if target_agent:
            human_user = author_user or self.env.user
            self._dispatch_to_ai_agent(
                agent_user=target_agent,
                human_user=human_user,
                text_content=clean_text,
                attachment_ids=attachment_ids,
            )

    def _dispatch_to_ai_agent(self, agent_user, human_user, text_content, attachment_ids=None):
        session = self.env['ai.agent.session'].sudo().search([
            ('channel_id', '=', self.id),
            ('agent_id', '=', agent_user.id),
            ('state', '=', 'active'),
        ], order='id desc', limit=1)

        if not session:
            session = self.env['ai.agent.session'].sudo().create({
                'name': f"Discuss: {self.name or agent_user.name}",
                'user_id': human_user.id,
                'agent_id': agent_user.id,
                'channel_id': self.id,
                'state': 'active',
            })

        bot_msg = self.sudo().with_context(
            mail_create_nosubscribe=True,
            skip_discuss_ai_thread=True,
        ).message_post(
            body=Markup('<p class="text-muted mb-0"><em>Thinking&#8230;</em></p>'),
            message_type='comment',
            subtype_xmlid='mail.mt_comment',
            author_id=agent_user.partner_id.id,
        )
        bot_msg.write({'ai_session_id': session.id})

        if self.env.context.get('no_discuss_async_spawn'):
            return bot_msg

        dbname = self.env.cr.dbname
        human_uid = human_user.id
        channel_id = self.id
        session_id = session.id
        agent_uid = agent_user.id
        placeholder_id = bot_msg.id
        att_ids = list(attachment_ids or [])

        def _launch():
            run_discuss_turn_async(
                dbname=dbname,
                uid=human_uid,
                channel_id=channel_id,
                session_id=session_id,
                agent_user_id=agent_uid,
                prompt_text=text_content,
                attachment_ids=att_ids,
                placeholder_msg_id=placeholder_id,
                resume_only=False,
            )

        self.env.cr.postcommit.add(_launch)
        return bot_msg

    def _strip_html_tags(self, html_text):
        if not html_text:
            return ""
        return _TAG_RE.sub('', html_text)
