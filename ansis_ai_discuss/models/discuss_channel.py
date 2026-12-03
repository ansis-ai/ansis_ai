# -*- coding: utf-8 -*-
import logging
from odoo import models, fields, api

_logger = logging.getLogger(__name__)


class DiscussChannel(models.Model):
    _inherit = 'discuss.channel'

    def _message_post_after_hook(self, message, msg_vals):
        """
        Hook called after a message is posted to a Discuss channel.
        Intercepts:
        1. 1-on-1 Direct Messages where the other member is an AI Virtual Agent.
        2. Group / Public channel messages where an AI Virtual Agent is @mentioned in partner_ids.
        """
        res = super()._message_post_after_hook(message, msg_vals)
        self._check_and_trigger_ai_agent(message, msg_vals)
        return res

    def _check_and_trigger_ai_agent(self, message, msg_vals):
        author_partner = message.author_id
        if not author_partner:
            return

        author_user = self.env['res.users'].search([('partner_id', '=', author_partner.id)], limit=1)
        if author_user and author_user.is_ai_agent:
            return

        body = message.body or ""
        clean_text = self._strip_html_tags(body).strip()
        if not clean_text:
            return

        target_agent = None

        # Scenario 1: 1-on-1 Direct Chat with an AI Agent
        if self.channel_type == 'chat':
            for partner in self.channel_member_ids.mapped('partner_id'):
                if partner.id != author_partner.id:
                    agent_user = self.env['res.users'].search([
                        ('partner_id', '=', partner.id),
                        ('is_ai_agent', '=', True),
                        ('active', '=', True)
                    ], limit=1)
                    if agent_user:
                        target_agent = agent_user
                        break

        # Scenario 2: @Mention in Group or Public Channel
        if not target_agent and message.partner_ids:
            for partner in message.partner_ids:
                agent_user = self.env['res.users'].search([
                    ('partner_id', '=', partner.id),
                    ('is_ai_agent', '=', True),
                    ('active', '=', True)
                ], limit=1)
                if agent_user:
                    target_agent = agent_user
                    break

        if target_agent:
            self._dispatch_to_ai_agent(target_agent, author_user or self.env.user, message, clean_text)

    def _dispatch_to_ai_agent(self, agent_user, human_user, message, text_content):
        session = self.env['ai.agent.session'].search([
            ('channel_id', '=', self.id),
            ('agent_id', '=', agent_user.id),
            ('state', '=', 'active'),
        ], limit=1)

        if not session:
            session = self.env['ai.agent.session'].create({
                'name': f"Chat: {self.name} - {agent_user.name}",
                'user_id': human_user.id,
                'agent_id': agent_user.id,
                'channel_id': self.id,
                'state': 'active',
            })

        session.append_message(
            role='user',
            content=text_content,
            user_id=human_user.id
        )

        _logger.info("Enqueuing AI Agent job for agent '%s' on channel '%s'", agent_user.name, self.name)
        self.env['ai.agent.processor'].with_delay().process_agent_message_job(
            session_id=session.id,
            channel_id=self.id,
            human_user_id=human_user.id,
            agent_user_id=agent_user.id,
            user_message=text_content
        )

    def _strip_html_tags(self, html_text):
        if not html_text:
            return ""
        import re
        clean = re.compile('<.*?>')
        return re.sub(clean, '', html_text)
