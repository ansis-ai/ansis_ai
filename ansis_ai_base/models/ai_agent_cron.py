# -*- coding: utf-8 -*-
import logging
from datetime import timedelta
from odoo import models, fields, api, _
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class AIAgentCron(models.Model):
    _name = 'ai.agent.cron'
    _description = 'AI Agent Autonomous Scheduled Job'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'next_run asc, id desc'

    name = fields.Char(string="Job Name", required=True, tracking=True)
    agent_id = fields.Many2one(
        'res.users',
        string="Executing AI Agent",
        domain=[('is_ai_agent', '=', True)],
        required=True,
        tracking=True
    )
    user_id = fields.Many2one(
        'res.users',
        string="User Security Context",
        required=True,
        default=lambda self: self.env.user,
        tracking=True
    )
    channel_id = fields.Many2one(
        'discuss.channel',
        string="Output Discuss Channel",
        help="Optional channel where the agent will post the resulting report or alerts."
    )

    interval_number = fields.Integer(string="Interval Number", default=1, required=True, tracking=True)
    interval_type = fields.Selection([
        ('minutes', 'Minutes'),
        ('hours', 'Hours'),
        ('days', 'Days'),
        ('weeks', 'Weeks'),
        ('months', 'Months'),
    ], string="Interval Unit", default='days', required=True, tracking=True)

    prompt_instruction = fields.Text(
        string="Autonomous Prompt / Goal",
        required=True,
        help="The prompt instructions the AI Agent will execute on schedule (e.g. 'Search for overdue customer invoices and post a summary table')."
    )

    last_run = fields.Datetime(string="Last Execution", readonly=True)
    next_run = fields.Datetime(
        string="Next Execution",
        default=fields.Datetime.now,
        required=True,
        tracking=True
    )
    cron_id = fields.Many2one(
        'ir.cron',
        string="Odoo System Scheduler (ir.cron)",
        ondelete='cascade',
        readonly=True,
        help="Linked native Odoo ir.cron scheduler record."
    )
    active = fields.Boolean(default=True, tracking=True)

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        for rec in records:
            rec._sync_ir_cron()
        return records

    def write(self, vals):
        res = super().write(vals)
        if any(f in vals for f in ['name', 'interval_number', 'interval_type', 'next_run', 'active', 'user_id']):
            for rec in self:
                rec._sync_ir_cron()
        return res

    def unlink(self):
        crons = self.mapped('cron_id')
        res = super().unlink()
        crons.unlink()
        return res

    def _sync_ir_cron(self):
        """
        Create or update underlying native Odoo ir.cron record to leverage Odoo platform scheduler.
        """
        self.ensure_one()
        ir_model = self.env['ir.model'].search([('model', '=', 'ai.agent.cron')], limit=1)
        if not ir_model:
            return

        cron_vals = {
            'name': f"AI Agent Cron: {self.name}",
            'model_id': ir_model.id,
            'state': 'code',
            'code': f"model.browse({self.id}).execute_job()",
            'interval_number': self.interval_number or 1,
            'interval_type': self.interval_type or 'days',
            'nextcall': self.next_run or fields.Datetime.now(),
            'user_id': self.user_id.id,
            'active': self.active,
        }

        if self.cron_id:
            self.cron_id.sudo().write(cron_vals)
        else:
            new_cron = self.env['ir.cron'].sudo().create(cron_vals)
            self.sudo().write({'cron_id': new_cron.id})

    def execute_job(self):
        """Execute the scheduled autonomous agent prompt using Odoo's native scheduler."""
        self.ensure_one()
        _logger.info("Odoo Scheduler executing AI Agent Cron: %s with Agent [%s]", self.name, self.agent_id.name)

        env = self.env
        session = env['ai.agent.session'].create({
            'name': f"Scheduled Job: {self.name}",
            'user_id': self.user_id.id,
            'agent_id': self.agent_id.id,
            'channel_id': self.channel_id.id if self.channel_id else False,
            'state': 'active',
        })

        session.append_message(
            role='user',
            content=f"[AUTONOMOUS SCHEDULED TRIGGER]\n{self.prompt_instruction}",
            user_id=self.user_id.id
        )

        env['ai.agent.processor'].with_delay().process_agent_message_job(
            session_id=session.id,
            channel_id=self.channel_id.id if self.channel_id else False,
            human_user_id=self.user_id.id,
            agent_user_id=self.agent_id.id,
            user_message=self.prompt_instruction
        )

        now = fields.Datetime.now()
        delta = self._get_interval_delta()
        next_call = now + delta
        self.sudo().write({
            'last_run': now,
            'next_run': next_call,
        })
        if self.cron_id:
            self.cron_id.sudo().write({'nextcall': next_call})

    def _get_interval_delta(self):
        self.ensure_one()
        num = self.interval_number or 1
        if self.interval_type == 'minutes':
            return timedelta(minutes=num)
        elif self.interval_type == 'hours':
            return timedelta(hours=num)
        elif self.interval_type == 'days':
            return timedelta(days=num)
        elif self.interval_type == 'weeks':
            return timedelta(weeks=num)
        elif self.interval_type == 'months':
            return timedelta(days=num * 30)
        return timedelta(days=1)

    def action_run_now(self):
        """Manual run button triggering immediate execution via native scheduler."""
        for rec in self:
            rec.execute_job()
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _("Job Triggered"),
                'message': _("Scheduled agent job has been enqueued."),
                'type': 'success',
                'sticky': False,
            }
        }

    def action_view_ir_cron(self):
        """Smart button to view the native Odoo scheduler record."""
        self.ensure_one()
        if not self.cron_id:
            self._sync_ir_cron()
        return {
            'type': 'ir.actions.act_window',
            'name': _("Odoo Scheduled Action"),
            'res_model': 'ir.cron',
            'res_id': self.cron_id.id,
            'view_mode': 'form',
            'target': 'current',
        }
