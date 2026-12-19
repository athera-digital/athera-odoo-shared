from odoo import fields, models

DEFAULT_WHATSAPP = (
    "Hello {partner}, this is {company}. A friendly reminder that {amount} is past due ({invoices}). "
    "Please let us know when the payment is made. Thank you."
)


class AtheraFollowupLevel(models.Model):
    _name = "athera.followup.level"
    _description = "Follow-up Level"
    _order = "sequence, id"

    name = fields.Char(required=True, translate=True)
    sequence = fields.Integer(default=10)
    delay = fields.Integer(string="Days After Due Date", required=True, default=3)
    company_id = fields.Many2one("res.company", help="Empty: used by every company.")
    active = fields.Boolean(default=True)
    send_email = fields.Boolean(string="Send E-mail", default=True)
    mail_template_id = fields.Many2one(
        "mail.template",
        string="E-mail Template",
        domain="[('model', '=', 'res.partner')]",
        default=lambda self: self.env.ref("athera_account_followup.mail_template_followup", raise_if_not_found=False),
    )
    send_whatsapp = fields.Boolean(string="WhatsApp Message", default=True)
    whatsapp_text = fields.Text(
        string="WhatsApp Text",
        translate=True,
        default=DEFAULT_WHATSAPP,
        help="Placeholders: {partner}, {amount}, {invoices}, {company}.",
    )
    log_count = fields.Integer(compute="_compute_log_count")

    _delay_positive = models.Constraint("CHECK(delay >= 0)", "The delay cannot be negative.")

    def _compute_log_count(self):
        counts = dict(
            self.env["athera.followup.log"]._read_group([("level_id", "in", self.ids)], ["level_id"], ["__count"])
        )
        for level in self:
            level.log_count = counts.get(level, 0)

    def action_open_logs(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.name,
            "res_model": "athera.followup.log",
            "view_mode": "list,pivot,graph",
            "domain": [("level_id", "=", self.id)],
        }
