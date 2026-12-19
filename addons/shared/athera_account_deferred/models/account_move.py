from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError


class AccountMoveLine(models.Model):
    _inherit = "account.move.line"

    athera_deferred_start_date = fields.Date(string="Start Date", help="First day of the period this line covers.")
    athera_deferred_end_date = fields.Date(string="End Date", help="Last day of the period this line covers.")

    @api.constrains("athera_deferred_start_date", "athera_deferred_end_date")
    def _check_athera_deferred_dates(self):
        for line in self:
            start, end = line.athera_deferred_start_date, line.athera_deferred_end_date
            if bool(start) != bool(end):
                raise ValidationError(self.env._("Set both the start and the end date of a deferred line, or neither."))
            if start and end < start:
                raise ValidationError(self.env._("The end date of a deferred line is before its start date."))


class AccountMove(models.Model):
    _inherit = "account.move"

    athera_deferral_id = fields.Many2one(
        "athera.deferral", string="Deferral", readonly=True, copy=False, index="btree_not_null", ondelete="restrict"
    )
    athera_source_deferral_ids = fields.One2many("athera.deferral", "source_move_id", string="Deferrals")
    athera_deferral_count = fields.Integer(
        compute="_compute_athera_deferral_count", string="Deferral Count", compute_sudo=True
    )

    @api.depends("athera_source_deferral_ids.state")
    def _compute_athera_deferral_count(self):
        for move in self:
            move.athera_deferral_count = len(move.athera_source_deferral_ids.filtered(lambda d: d.state != "cancelled"))

    def _post(self, soft=True):
        posted = super()._post(soft=soft)
        posted.filtered(lambda m: m.is_invoice(include_receipts=True))._athera_create_deferrals()
        return posted

    def _athera_create_deferrals(self):
        existing = set(
            self.env["athera.deferral"]
            .sudo()
            .search([("source_move_id", "in", self.ids), ("state", "!=", "cancelled")])
            .source_line_id.ids
        )
        deferrals = self.env["athera.deferral"].sudo()
        for move in self:
            month = (move.date.year, move.date.month)
            lines = self.env["account.move.line"]
            for line in move.invoice_line_ids:
                start, end = line.athera_deferred_start_date, line.athera_deferred_end_date
                if (
                    line.display_type == "product"
                    and start
                    and line.id not in existing
                    and not move.currency_id.is_zero(line.balance)
                    and ((start.year, start.month) != month or (end.year, end.month) != month)
                ):
                    lines |= line
            if not lines:
                continue
            company = move.company_id
            revenue = move.is_sale_document(include_receipts=True)
            deferred_account = (
                company.athera_deferred_revenue_account_id if revenue else company.athera_deferred_expense_account_id
            )
            if not deferred_account or not company.athera_deferred_journal_id:
                raise UserError(
                    self.env._(
                        "Set the deferred revenue account, the deferred expense account and the deferral journal in "
                        "Accounting settings (Deferrals) before posting %s.",
                        move.display_name,
                    )
                )
            for line in lines:
                if line.account_id.internal_group not in ("income", "expense"):
                    raise UserError(
                        self.env._(
                            "Line %(line)s on %(move)s has deferral dates but account %(account)s is not an income or "
                            "expense account.",
                            line=line.name or line.product_id.display_name,
                            move=move.display_name,
                            account=line.account_id.display_name,
                        )
                    )
                deferrals |= (
                    self.env["athera.deferral"]
                    .sudo()
                    .create(
                        {
                            "name": f"{move.name} – {line.name or line.product_id.display_name or ''}".strip(" –"),
                            "company_id": company.id,
                            "kind": "revenue" if revenue else "expense",
                            "source_move_id": move.id,
                            "source_line_id": line.id,
                            "partner_id": move.commercial_partner_id.id,
                            "account_id": line.account_id.id,
                            "deferred_account_id": deferred_account.id,
                            "journal_id": company.athera_deferred_journal_id.id,
                            "analytic_distribution": line.analytic_distribution,
                            "amount": -line.balance if revenue else line.balance,
                            "start_date": line.athera_deferred_start_date,
                            "end_date": line.athera_deferred_end_date,
                            "method": company.athera_deferred_method,
                        }
                    )
                )
        deferrals._build()

    def button_draft(self):
        self.sudo().athera_source_deferral_ids._cancel()
        return super().button_draft()

    def action_open_athera_source_deferrals(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id("athera_account_deferred.action_deferral_all")
        action["domain"] = [("source_move_id", "=", self.id)]
        action["context"] = {"create": False}
        return action

    def action_open_athera_deferral(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "res_model": "athera.deferral",
            "view_mode": "form",
            "res_id": self.athera_deferral_id.id,
        }
