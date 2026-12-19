from odoo import api, fields, models
from odoo.exceptions import UserError


class AtheraDeferralLine(models.Model):
    _name = "athera.deferral.line"
    _description = "Deferral Recognition Line"
    _order = "date, id"

    deferral_id = fields.Many2one("athera.deferral", required=True, ondelete="cascade", index=True)
    company_id = fields.Many2one(related="deferral_id.company_id", store=True)
    currency_id = fields.Many2one(related="deferral_id.currency_id")
    kind = fields.Selection(related="deferral_id.kind", store=True)
    state = fields.Selection(related="deferral_id.state", store=True)
    account_id = fields.Many2one(related="deferral_id.account_id", store=True)
    partner_id = fields.Many2one(related="deferral_id.partner_id", store=True)
    date = fields.Date(required=True)
    amount = fields.Monetary(required=True)
    move_id = fields.Many2one("account.move", string="Journal Entry", readonly=True, copy=False)
    posted = fields.Boolean(string="Recognised", compute="_compute_posted", store=True)

    @api.depends("move_id")
    def _compute_posted(self):
        for line in self:
            line.posted = bool(line.move_id)

    @api.ondelete(at_uninstall=False)
    def _unlink_unposted(self):
        if any(line.move_id for line in self):
            raise UserError(self.env._("A recognised line cannot be deleted."))

    def _post(self):
        for line in self.sorted(lambda r: (r.date, r.id)):
            deferral = line.deferral_id
            balance = deferral._source_balance(line.amount)
            label = self.env._("Recognition %(name)s %(month)s", name=deferral.name, month=line.date.strftime("%m/%Y"))
            line.move_id = deferral._create_move(
                line.date,
                label,
                [(deferral.deferred_account_id, -balance, label, False), (deferral.account_id, balance, label, True)],
            )
        self.deferral_id._close_if_done()
