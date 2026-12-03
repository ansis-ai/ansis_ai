# -*- coding: utf-8 -*-
from odoo import models, fields, api, _


class AIUserProfile(models.Model):
    _name = 'ai.user.profile'
    _description = 'AI User Profile (USER.md Context)'
    _rec_name = 'user_id'

    user_id = fields.Many2one('res.users', string="User", required=True, ondelete='cascade', index=True)
    partner_id = fields.Many2one('res.partner', related='user_id.partner_id', string="Partner", readonly=True)
    
    preferred_language = fields.Char(string="Preferred Language", default="English")
    timezone = fields.Selection(related='user_id.tz', string="Timezone", readonly=True)
    
    user_markdown = fields.Text(
        string="USER.md (User Context & Persona)",
        help="Markdown notes describing the user, background, role, working preferences, and communication style.",
        default="""# User Profile
- **Role**: Team Member
- **Communication Style**: Direct, concise, structured.
- **Key Focus**: Execution, accuracy, and operational efficiency.
"""
    )
    
    preferences_json = fields.Text(
        string="Preferences (JSON)",
        default="{}",
        help="JSON structured user preferences."
    )
    
    notes = fields.Text(string="System Notes")
    memory_ids = fields.One2many('ai.agent.memory', 'user_id', string="Active Long-Term Memories")
    active = fields.Boolean(default=True)

    _sql_constraints = [
        ('user_uniq', 'unique(user_id)', 'A user profile already exists for this user!'),
    ]

    @api.model
    def get_or_create_profile(self, user):
        """Retrieve profile or create initial default profile."""
        profile = self.search([('user_id', '=', user.id)], limit=1)
        if not profile:
            profile = self.create({
                'user_id': user.id,
                'preferred_language': user.lang or 'English',
                'user_markdown': f"""# User Profile: {user.name}
- **Email**: {user.email or 'N/A'}
- **Company**: {user.company_id.name}
- **Language**: {user.lang or 'English'}
- **Communication Style**: Direct and concise.
"""
            })
        return profile

    def to_prompt_context(self):
        """Format user profile as markdown text for LLM system prompt context."""
        self.ensure_one()
        context_parts = []
        if self.user_markdown:
            context_parts.append(self.user_markdown.strip())
        return "\n\n".join(context_parts)
