from odoo import api, fields, models
from odoo.exceptions import UserError

LOCK_FIELDS = ("fiscalyear_lock_date", "tax_lock_date", "sale_lock_date", "purchase_lock_date", "hard_lock_date")


class AtheraAccountingLockWizard(models.TransientModel):
    _name = "athera.accounting.lock.wizard"
    _description = "Lock Dates"

    company_id = fields.Many2one("res.company", required=True, readonly=True, default=lambda self: self.env.company)
    fiscalyear_lock_date = fields.Date(
        string="Global Lock Date", help="No entry on or before this date (CE lock exceptions apply)."
    )
    tax_lock_date = fields.Date(string="Tax Return Lock Date", help="No entry with taxes on or before this date.")
    sale_lock_date = fields.Date(string="Sales Lock Date", help="No sales document on or before this date.")
    purchase_lock_date = fields.Date(string="Purchase Lock Date", help="No purchase document on or before this date.")
    hard_lock_date = fields.Date(
        string="Hard Lock Date", help="Irreversible: cannot be removed or moved back, no exceptions."
    )
    hard_lock_confirmed = fields.Boolean(string="I understand the hard lock cannot be undone")
    hard_lock_changed = fields.Boolean(compute="_compute_hard_lock_changed")

    @api.model
    def default_get(self, fields_list):
        values = super().default_get(fields_list)
        company = self.env["res.company"].browse(values.get("company_id")) or self.env.company
        for name in LOCK_FIELDS:
            if name in fields_list:
                values[name] = company[name]
        return values

    @api.depends("hard_lock_date", "company_id")
    def _compute_hard_lock_changed(self):
        for wizard in self:
            wizard.hard_lock_changed = wizard.hard_lock_date != wizard.company_id.hard_lock_date

    @api.model
    def action_open(self):
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Lock Dates"),
            "res_model": self._name,
            "view_mode": "form",
            "target": "new",
        }

    def action_save(self):
        self.ensure_one()
        changes = {name: self[name] for name in LOCK_FIELDS if self[name] != self.company_id[name]}
        if "hard_lock_date" in changes and not self.hard_lock_confirmed:
            raise UserError(self.env._("Tick the confirmation: a hard lock date cannot be removed or moved back."))
        if changes:
            # Only Accounting managers reach this wizard (access rules); company records are writable
            # by Settings users only, hence sudo. CE still validates (hard lock only forward, no drafts or
            # unreconciled lines) and tracks the change in the company chatter under the current user.
            self.company_id.sudo().write(changes)
        return {"type": "ir.actions.act_window_close"}
