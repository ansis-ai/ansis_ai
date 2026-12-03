# -*- coding: utf-8 -*-
import json
import logging
from odoo import models, fields, api, _
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class AIAgentApproval(models.Model):
    _name = 'ai.agent.approval'
    _description = 'AI Agent Action Approval Request'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'id desc'

    session_id = fields.Many2one('ai.agent.session', string="Session", ondelete='cascade', index=True)
    agent_id = fields.Many2one('res.users', string="Requesting Agent", domain=[('is_ai_agent', '=', True)], required=True, tracking=True)
    user_id = fields.Many2one('res.users', string="Target User Context", required=True, tracking=True)
    skill_id = fields.Many2one('ai.skill', string="Skill / Tool to Execute", required=True, tracking=True)
    
    arguments_json = fields.Text(string="Arguments (JSON)", required=True)
    reason = fields.Text(string="Reason / Impact Description", required=True)

    status = fields.Selection([
        ('pending', 'Pending Approval'),
        ('approved', 'Approved & Executed'),
        ('rejected', 'Rejected'),
    ], string="Status", default='pending', required=True, index=True, tracking=True)

    approver_id = fields.Many2one('res.users', string="Approved / Rejected By", tracking=True)
    action_result = fields.Text(string="Execution Output")

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        for rec in records:
            rec._create_approval_activity()
        return records

    def _create_approval_activity(self):
        """
        Creates a native Odoo mail.activity for the target user / manager.
        """
        self.ensure_one()
        activity_type = self.env.ref('mail.mail_activity_data_todo', raise_if_not_found=False)
        if not activity_type:
            activity_type = self.env['mail.activity.type'].search([('category', '=', 'default')], limit=1)

        if activity_type and self.user_id:
            try:
                self.activity_schedule(
                    activity_type_id=activity_type.id,
                    summary=_("Action Approval Required: %s") % self.skill_id.name,
                    note=_("AI Agent <b>%s</b> requested to execute skill <b>%s</b>.<br/><b>Reason</b>: %s") % (
                        self.agent_id.name, self.skill_id.name, self.reason
                    ),
                    user_id=self.user_id.id,
                )
            except Exception as e:
                _logger.warning("Could not schedule approval activity: %s", e)

    def action_approve(self):
        """Approve and execute the pending skill."""
        self.ensure_one()
        if self.status != 'pending':
            raise UserError(_("This approval request is not pending."))

        try:
            args = json.loads(self.arguments_json)
        except Exception:
            args = {}

        result = self.skill_id.with_context(bypass_approval=True).execute(
            args,
            human_user=self.user_id,
            agent_user=self.agent_id,
            session=self.session_id
        )

        result_str = json.dumps(result, default=str)
        self.write({
            'status': 'approved',
            'approver_id': self.env.uid,
            'action_result': result_str,
        })

        # Mark pending activities done
        self.activity_feedback(feedback=_("Approved and executed by %s") % self.env.user.name)

        if self.session_id and self.session_id.channel_id:
            self.session_id.channel_id.message_post(
                body=f"✅ **Action Approved by {self.env.user.name}**: `{self.skill_id.name}` was executed successfully.",
                message_type='comment',
                subtype_xmlid='mail.mt_comment',
                author_id=self.agent_id.partner_id.id,
            )

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _("Action Approved"),
                'message': _("Skill '%s' executed successfully.") % self.skill_id.name,
                'type': 'success',
                'sticky': False,
            }
        }

    def action_reject(self):
        """Reject the pending skill execution."""
        self.ensure_one()
        if self.status != 'pending':
            raise UserError(_("This approval request is not pending."))

        self.write({
            'status': 'rejected',
            'approver_id': self.env.uid,
            'action_result': "Action was rejected by user.",
        })

        # Mark pending activities done
        self.activity_feedback(feedback=_("Rejected by %s") % self.env.user.name)

        if self.session_id and self.session_id.channel_id:
            self.session_id.channel_id.message_post(
                body=f"❌ **Action Rejected by {self.env.user.name}**: `{self.skill_id.name}` was cancelled.",
                message_type='comment',
                subtype_xmlid='mail.mt_comment',
                author_id=self.agent_id.partner_id.id,
            )

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _("Action Rejected"),
                'message': _("Skill execution was rejected."),
                'type': 'warning',
                'sticky': False,
            }
        }
