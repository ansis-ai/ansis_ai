# -*- coding: utf-8 -*-
import json
import logging
from odoo import models, fields, api, _
from odoo.exceptions import UserError, AccessError
from odoo.tools.safe_eval import safe_eval

_logger = logging.getLogger(__name__)


class AISkill(models.Model):
    _name = 'ai.skill'
    _description = 'AI Agent Skill / Tool'
    _order = 'sequence, name'

    name = fields.Char(string="Skill Name", required=True)
    code = fields.Char(
        string="Tool Code (Function Name)",
        required=True,
        index=True,
        help="Unique identifier for LLM function calling (e.g., odoo_search_read, create_invoice)."
    )
    sequence = fields.Integer(default=10)
    category = fields.Selection([
        ('system', 'System / Data Access'),
        ('crm', 'CRM / Sales'),
        ('accounting', 'Accounting & Finance'),
        ('inventory', 'Inventory & Operations'),
        ('knowledge', 'Knowledge & Search'),
        ('planning', 'Planning & Management'),
        ('custom', 'Custom Business Logic'),
    ], string="Category", default='system', required=True)

    description = fields.Text(
        string="Description (Prompt for LLM)",
        required=True,
        help="Clear description explaining to the LLM what this tool does, when to use it, and what it returns."
    )
    input_schema = fields.Text(
        string="Input JSON Schema",
        default="""{
  "type": "object",
  "properties": {},
  "required": []
}""",
        help="OpenAPI / JSON Schema defining the expected parameters."
    )
    output_schema = fields.Text(
        string="Output JSON Schema",
        default="""{
  "type": "object",
  "properties": {
    "success": {"type": "boolean"},
    "result": {}
  }
}""",
        help="Optional JSON Schema describing return structure."
    )

    skill_type = fields.Selection([
        ('python_method', 'Model Python Method'),
        ('server_action', 'Odoo Server Action (ir.actions.server)'),
        ('composite', 'Composite Skill Actions'),
        ('safe_eval', 'SafeEval Python Code'),
    ], string="Execution Type", default='python_method', required=True)

    model_id = fields.Many2one(
        'ir.model',
        string="Target Model",
        ondelete='set null',
        help="Odoo model on which the method is defined."
    )
    model_name = fields.Char(related='model_id.model', readonly=True, store=True)
    method_name = fields.Char(
        string="Method Name",
        help="Name of the Python method to invoke on the model."
    )

    action_server_id = fields.Many2one(
        'ir.actions.server',
        string="Linked Server Action",
        ondelete='set null',
        help="Standard Odoo Server Action executed when this skill is called."
    )

    code_snippet = fields.Text(
        string="Python Code Snippet",
        help="Python code to evaluate with safe_eval. Available variables: env, user, agent, session, args, json, datetime."
    )

    group_id = fields.Many2one(
        'res.groups',
        string="Required Security Group",
        help="Human user must belong to this group to execute this skill. If empty, all users can execute."
    )

    approval_required = fields.Boolean(
        string="Human Approval Required",
        default=False,
        help="If checked, executing this skill creates a pending approval request and requires human confirmation before execution."
    )

    action_ids = fields.One2many(
        'ai.skill.action',
        'skill_id',
        string="Composite Actions",
        help="Ordered list of composite actions to execute."
    )

    active = fields.Boolean(default=True)

    _sql_constraints = [
        ('code_unique', 'unique(code)', 'The skill code (tool name) must be unique!'),
    ]

    def to_openai_tool(self):
        """
        Export skill definition as standard OpenAI tool / function calling schema.
        """
        self.ensure_one()
        parameters = {"type": "object", "properties": {}, "required": []}
        if self.input_schema:
            try:
                parameters = json.loads(self.input_schema)
            except Exception as e:
                _logger.warning("Invalid JSON in input_schema for skill %s: %s", self.code, e)

        desc = self.description or self.name
        if self.approval_required:
            desc += " [NOTE: This tool requires human user approval before execution]."

        return {
            "type": "function",
            "function": {
                "name": self.code,
                "description": desc,
                "parameters": parameters,
            }
        }

    def execute(self, arguments, human_user=None, agent_user=None, session=None):
        """
        Execute skill in the context of the human user.
        """
        self.ensure_one()
        if not self.active:
            return {"success": False, "error": f"Skill '{self.code}' is inactive."}

        # Check Human-in-the-loop Approval Requirement
        if self.approval_required and not self.env.context.get('bypass_approval'):
            approval_req = self.env['ai.agent.approval'].create({
                'session_id': session.id if session else False,
                'agent_id': agent_user.id if agent_user else self.env.uid,
                'user_id': human_user.id if human_user else self.env.uid,
                'skill_id': self.id,
                'arguments_json': json.dumps(arguments) if isinstance(arguments, dict) else str(arguments),
                'reason': arguments.get('reason') or f"Execution of high-impact skill '{self.name}'.",
                'status': 'pending',
            })
            if session and session.channel_id:
                session.channel_id.message_post(
                    body=f"⚠️ **Action Requires Approval**: AI Agent requested to execute `{self.name}` with parameters `{json.dumps(arguments)}`. Please review in Action Approvals.",
                    message_type='comment',
                    subtype_xmlid='mail.mt_comment',
                    author_id=agent_user.partner_id.id if agent_user else False,
                )
            return {
                "success": False,
                "approval_required": True,
                "approval_id": approval_req.id,
                "message": f"Action paused: '{self.name}' requires human approval. Approval request #{approval_req.id} created.",
            }

        # 1. Security Check
        if human_user and self.group_id:
            if not human_user.has_group(self.group_id.get_external_id().get(self.group_id.id, '')):
                if self.group_id.id not in human_user.groups_id.ids:
                    return {
                        "success": False,
                        "error": f"Access Denied: User '{human_user.name}' does not belong to required group '{self.group_id.name}' to execute skill '{self.name}'."
                    }

        # 2. Context Environment Switch
        env = self.env(user=human_user) if human_user else self.env

        # 3. Parse arguments
        if isinstance(arguments, str):
            try:
                arguments = json.loads(arguments)
            except Exception:
                arguments = {"query": arguments}
        if not isinstance(arguments, dict):
            arguments = {}

        # 4. Dispatch based on skill_type
        try:
            if self.skill_type == 'python_method':
                res = self._execute_python_method(env, arguments)
            elif self.skill_type == 'server_action':
                res = self._execute_server_action(env, arguments, human_user)
            elif self.skill_type == 'composite':
                res = self._execute_composite(env, arguments)
            elif self.skill_type == 'safe_eval':
                res = self._execute_safe_eval(env, arguments, human_user, agent_user, session)
            else:
                return {"success": False, "error": f"Unsupported skill type '{self.skill_type}'."}

            return {"success": True, "result": res}
        except AccessError as e:
            _logger.warning("Access error during skill %s execution: %s", self.code, e)
            return {"success": False, "error": f"Permission Error: {str(e)}"}
        except Exception as e:
            _logger.error("Error executing skill %s: %s", self.code, e, exc_info=True)
            return {"success": False, "error": f"Execution Error: {str(e)}"}

    def _execute_python_method(self, env, arguments):
        if not self.model_name or not self.method_name:
            raise UserError(_("Target model and method name are required for Python Method skills."))

        if self.model_name not in env:
            raise UserError(_("Model '%s' does not exist in Odoo.") % self.model_name)

        model_obj = env[self.model_name]
        if not hasattr(model_obj, self.method_name):
            raise UserError(_("Method '%s' not found on model '%s'.") % (self.method_name, self.model_name))

        method = getattr(model_obj, self.method_name)

        res_id = arguments.pop('res_id', None) or arguments.pop('id', None)
        if res_id:
            record = model_obj.browse(int(res_id)).exists()
            if not record:
                raise UserError(_("Record ID %s not found in model %s.") % (res_id, self.model_name))
            record_method = getattr(record, self.method_name)
            return record_method(**arguments)
        else:
            return method(**arguments)

    def _execute_server_action(self, env, arguments, human_user):
        if not self.action_server_id:
            raise UserError(_("No Server Action linked to skill '%s'.") % self.name)
        res_id = arguments.get('id') or arguments.get('res_id')
        context = dict(env.context)
        context.update(arguments)
        action = self.action_server_id.with_user(human_user).with_context(**context)
        if res_id and action.model_id:
            return action.with_context(active_id=int(res_id), active_ids=[int(res_id)], active_model=action.model_id.model).run()
        return action.run()

    def _execute_composite(self, env, arguments):
        if not self.action_ids:
            return {"message": "No composite actions defined."}

        context_data = dict(arguments)
        action_results = []

        for action in self.action_ids:
            res = action.run_action(env, context_data)
            action_results.append({
                "action": action.name,
                "result": res,
            })
            context_data['last_result'] = res

        return {"steps": action_results, "final_result": context_data.get('last_result')}

    def _execute_safe_eval(self, env, arguments, human_user, agent_user, session=None):
        if not self.code_snippet:
            return {"message": "No code snippet provided."}

        eval_context = {
            'env': env,
            'user': human_user or env.user,
            'agent': agent_user,
            'session': session,
            'args': arguments,
            'json': json,
            'result': None,
        }
        safe_eval(self.code_snippet, eval_context, mode='exec', nocopy=True)
        return eval_context.get('result')


class AISkillAction(models.Model):
    _name = 'ai.skill.action'
    _description = 'Composite Skill Action'
    _order = 'sequence, id'

    skill_id = fields.Many2one('ai.skill', string="Parent Skill", required=True, ondelete='cascade')
    sequence = fields.Integer(default=10)
    name = fields.Char(string="Action Name", required=True)

    action_type = fields.Selection([
        ('search_read', 'Search & Read Records'),
        ('create', 'Create Record'),
        ('write', 'Update Record'),
        ('method_call', 'Call Model Method'),
    ], string="Action Type", default='search_read', required=True)

    target_model_id = fields.Many2one('ir.model', string="Target Model", required=True, ondelete='cascade')
    target_model_name = fields.Char(related='target_model_id.model', readonly=True, store=True)
    target_method = fields.Char(string="Method Name")

    domain_expr = fields.Char(string="Domain Expression")
    fields_list = fields.Char(string="Fields to Read", default="id,name,display_name")
    values_expr = fields.Text(string="Values Expression")

    def run_action(self, env, context_data):
        self.ensure_one()
        model_obj = env[self.target_model_name]
        eval_ctx = {'args': context_data, 'env': env, 'user': env.user}

        if self.action_type == 'search_read':
            domain = []
            if self.domain_expr:
                domain = safe_eval(self.domain_expr, eval_ctx)
            fields_to_read = [f.strip() for f in (self.fields_list or "id,display_name").split(',') if f.strip()]
            limit = int(context_data.get('limit', 10))
            return model_obj.search_read(domain, fields=fields_to_read, limit=limit)

        elif self.action_type == 'create':
            values = {}
            if self.values_expr:
                values = safe_eval(self.values_expr, eval_ctx)
            record = model_obj.create(values)
            return {"id": record.id, "display_name": record.display_name}

        elif self.action_type == 'write':
            res_id = context_data.get('id') or context_data.get('res_id')
            if not res_id:
                raise UserError(_("Record ID is required for write action."))
            record = model_obj.browse(int(res_id)).exists()
            if not record:
                raise UserError(_("Record %s not found.") % res_id)
            values = {}
            if self.values_expr:
                values = safe_eval(self.values_expr, eval_ctx)
            record.write(values)
            return {"id": record.id, "success": True}

        elif self.action_type == 'method_call':
            if not self.target_method or not hasattr(model_obj, self.target_method):
                raise UserError(_("Method '%s' not found on model '%s'.") % (self.target_method, self.target_model_name))
            method = getattr(model_obj, self.target_method)
            return method(**context_data)
