from odoo import fields, models


class AtheraFollowupLog(models.Model):
    _name = "athera.followup.log"
    _description = "Follow-up Log"
    _order = "date desc, id desc"

    date = fields.Datetime(required=True, default=fields.Datetime.now, readonly=True)
    partner_id = fields.Many2one("res.partner", string="Customer", required=True, readonly=True, index=True)
    company_id = fields.Many2one("res.company", required=True, readonly=True)
    currency_id = fields.Many2one(related="company_id.currency_id")
    level_id = fields.Many2one("athera.followup.level", readonly=True)
    channel = fields.Selection([("email", "E-mail"), ("whatsapp", "WhatsApp")], required=True, readonly=True)
    overdue_amount = fields.Monetary(readonly=True)
    user_id = fields.Many2one("res.users", default=lambda self: self.env.user, readonly=True)
