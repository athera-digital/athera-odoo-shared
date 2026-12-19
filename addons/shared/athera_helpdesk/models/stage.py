from odoo import fields, models


class AtheraHelpdeskStage(models.Model):
    _name = "athera.helpdesk.stage"
    _description = "Helpdesk Stage"
    _order = "sequence, id"

    name = fields.Char(required=True, translate=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    description = fields.Text(translate=True)
    fold = fields.Boolean(
        string="Closed Stage", help="Tickets in this stage are closed; the stage is folded in the kanban view."
    )
    is_default = fields.Boolean(string="Default for New Teams", help="New teams get this stage.")
    team_ids = fields.Many2many(
        "athera.helpdesk.team",
        "athera_helpdesk_stage_team_rel",
        "stage_id",
        "team_id",
        string="Teams",
        help="Teams that use this stage.",
    )
    template_id = fields.Many2one(
        "mail.template",
        string="E-mail on Entering",
        domain="[('model', '=', 'athera.helpdesk.ticket')]",
        help="Sent to the customer when a ticket enters this stage.",
    )
    rating_template_id = fields.Many2one(
        "mail.template",
        string="Rating Request",
        domain="[('model', '=', 'athera.helpdesk.ticket')]",
        help="Closed stages of teams with ratings: sent to the customer when a ticket enters this stage.",
    )
