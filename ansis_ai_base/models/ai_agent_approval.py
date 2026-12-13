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
    skill_id = fields.Many2one('ai.skill', string="Skill / Tool to Execute", required=False, tracking=True)
    request_type = fields.Selection([
        ('approval', 'Action Approval'),
        ('clarification', 'Clarification Question'),
    ], string="Request Type", default='approval', required=True, index=True)
    question_options_json = fields.Text(string="Clarification Options (JSON)")
    user_answer = fields.Text(string="User Clarification Answer")
    decision_scope = fields.Selection([
        ('once', 'Allow Once'),
        ('session', 'Allow for This Chat'),
        ('denied', 'Denied'),
    ], string="Decision Scope")
    tool_call_id = fields.Char(string="Tool Call ID")

    arguments_json = fields.Text(string="Arguments (JSON)", required=True, default="{}")
    reason = fields.Text(string="Reason / Impact Description", required=True)

    status = fields.Selection([
        ('pending', 'Pending Approval'),
        ('approved', 'Approved & Executed'),
        ('rejected', 'Rejected'),
    ], string="Status", default='pending', required=True, index=True, tracking=True)

    approver_id = fields.Many2one('res.users', string="Approved / Rejected By", tracking=True)
    action_result = fields.Text(string="Execution Output")

    def _notify_workspace_bus(self, event_type='approval_updated'):
        """Send lightweight realtime update to the target user's workspace bus."""
        for rec in self:
            if not rec.user_id or not rec.user_id.partner_id:
                continue
            try:
                self.env['bus.bus']._sendone(
                    rec.user_id.partner_id,
                    'ansis_ai_workspace/event',
                    {
                        'type': event_type,
                        'approval_id': rec.id,
                        'session_id': rec.session_id.id if rec.session_id else False,
                        'status': rec.status,
                        'request_type': rec.request_type,
                    },
                )
            except Exception as e:
                _logger.debug("Workspace bus notification skipped: %s", e)

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        for rec in records:
            rec._create_approval_activity()
            rec._notify_workspace_bus('approval_created')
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
                title = (
                    _("Clarification Needed")
                    if self.request_type == 'clarification'
                    else _("Action Approval Required: %s") % (self.skill_id.name if self.skill_id else _("Action"))
                )
                skill_label = self.skill_id.name if self.skill_id else _("Clarification")
                self.activity_schedule(
                    activity_type_id=activity_type.id,
                    summary=title,
                    note=_("AI Agent <b>%s</b> requested <b>%s</b>.<br/><b>Reason</b>: %s") % (
                        self.agent_id.name, skill_label, self.reason
                    ),
                    user_id=self.user_id.id,
                )
            except Exception as e:
                _logger.warning("Could not schedule approval activity: %s", e)

    def action_approve_with_scope(self, scope='once', answer=None):
        """Approve with scope ('once' or 'session') or submit a clarification answer."""
        self.ensure_one()
        if self.status != 'pending':
            raise UserError(_("This approval request is not pending."))

        if self.request_type == 'clarification':
            ans_text = (answer or "").strip()
            result = {"success": True, "answer": ans_text}
            result_str = json.dumps(result, default=str)
            self.write({
                'status': 'approved',
                'decision_scope': 'once',
                'user_answer': ans_text,
                'approver_id': self.env.uid,
                'action_result': result_str,
            })
            self.activity_feedback(['mail.mail_activity_data_todo'], feedback=_("Answered by %s") % self.env.user.name)
            if self.session_id and self.tool_call_id:
                self.session_id.append_message(
                    role='tool',
                    content=result_str,
                    tool_call_id=self.tool_call_id,
                    user_id=self.user_id.id,
                    approval_id=self.id,
                )
            self._notify_workspace_bus('approval_updated')
            return {'status': 'approved', 'result': result}

        if not self.skill_id:
            raise UserError(_("No skill linked to this approval request."))

        try:
            args = json.loads(self.arguments_json or "{}")
        except Exception:
            args = {}

        if scope == 'session' and self.session_id and self.user_id:
            existing_grant = self.env['ai.session.skill.grant'].sudo().search([
                ('session_id', '=', self.session_id.id),
                ('skill_id', '=', self.skill_id.id),
                ('user_id', '=', self.user_id.id),
            ], limit=1)
            if not existing_grant:
                self.env['ai.session.skill.grant'].sudo().create({
                    'session_id': self.session_id.id,
                    'skill_id': self.skill_id.id,
                    'user_id': self.user_id.id,
                })

        result = self.skill_id.with_context(bypass_approval=True).execute(
            args,
            human_user=self.user_id,
            agent_user=self.agent_id,
            session=self.session_id,
        )

        result_str = json.dumps(result, default=str)
        self.write({
            'status': 'approved',
            'decision_scope': 'session' if scope == 'session' else 'once',
            'approver_id': self.env.uid,
            'action_result': result_str,
        })

        self.activity_feedback(['mail.mail_activity_data_todo'], feedback=_("Approved (%s) and executed by %s") % (scope, self.env.user.name))

        if self.session_id and self.tool_call_id:
            self.session_id.append_message(
                role='tool',
                content=result_str,
                tool_call_id=self.tool_call_id,
                user_id=self.user_id.id,
                approval_id=self.id,
            )

        if self.session_id and self.session_id.channel_id:
            self.session_id.channel_id.message_post(
                body=f"✅ **Action Approved by {self.env.user.name}**: `{self.skill_id.name}` was executed successfully.",
                message_type='comment',
                subtype_xmlid='mail.mt_comment',
                author_id=self.agent_id.partner_id.id,
            )

        self._notify_workspace_bus('approval_updated')
        return {'status': 'approved', 'result': result}

    def action_approve(self):
        """Approve and execute the pending skill."""
        self.ensure_one()
        self.action_approve_with_scope(scope='once')
        skill_label = self.skill_id.name if self.skill_id else _("Clarification")
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _("Action Approved"),
                'message': _("Skill '%s' executed successfully.") % skill_label,
                'type': 'success',
                'sticky': False,
            }
        }

    def action_reject(self):
        """Reject the pending skill execution."""
        self.ensure_one()
        if self.status != 'pending':
            raise UserError(_("This approval request is not pending."))

        result_obj = {"success": False, "rejected": True, "error": "Action was rejected by user."}
        result_str = json.dumps(result_obj)
        self.write({
            'status': 'rejected',
            'decision_scope': 'denied',
            'approver_id': self.env.uid,
            'action_result': result_str,
        })

        self.activity_feedback(['mail.mail_activity_data_todo'], feedback=_("Rejected by %s") % self.env.user.name)

        if self.session_id and self.tool_call_id:
            self.session_id.append_message(
                role='tool',
                content=result_str,
                tool_call_id=self.tool_call_id,
                user_id=self.user_id.id,
                approval_id=self.id,
            )

        if self.session_id and self.session_id.channel_id:
            skill_label = self.skill_id.name if self.skill_id else _("Clarification")
            self.session_id.channel_id.message_post(
                body=f"❌ **Action Rejected by {self.env.user.name}**: `{skill_label}` was cancelled.",
                message_type='comment',
                subtype_xmlid='mail.mt_comment',
                author_id=self.agent_id.partner_id.id,
            )

        self._notify_workspace_bus('approval_updated')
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
