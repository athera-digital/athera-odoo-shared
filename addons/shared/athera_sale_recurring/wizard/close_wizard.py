from odoo import api, fields, models
from odoo.exceptions import UserError


class AtheraRecurringCloseWizard(models.TransientModel):
    _name = "athera.recurring.close.wizard"
    _description = "Close Subscription"

    order_id = fields.Many2one("sale.order", required=True, readonly=True)
    when = fields.Selection(
        [("today", "Today"), ("period_end", "End of the Current Period"), ("date", "On a Date")],
        default="period_end",
        required=True,
    )
    close_date = fields.Date(compute="_compute_close_date", store=True, readonly=False)
    reason_id = fields.Many2one("athera.recurring.close.reason", string="Reason", required=True)
    note = fields.Text()

    @api.depends("when", "order_id")
    def _compute_close_date(self):
        today = fields.Date.context_today(self)
        for wizard in self:
            if wizard.when == "period_end" and wizard.order_id.athera_anchor_date:
                wizard.close_date = wizard.order_id._athera_current_period(today)[1]
            elif wizard.when != "date" or not wizard.close_date:
                wizard.close_date = today

    def action_close(self):
        self.ensure_one()
        if not self.close_date:
            raise UserError(self.env._("Set the close date."))
        self.order_id._athera_close(self.close_date, self.reason_id, self.note)
        return {"type": "ir.actions.act_window_close"}
