from odoo import fields, models, tools


class AtheraAccountingTaxSummary(models.Model):
    """Posted tax journal items: output tax (sales) and input tax (purchases) per tax."""

    _name = "athera.accounting.tax.summary"
    _description = "Tax Summary"
    _auto = False
    _order = "date desc, id desc"

    move_line_id = fields.Many2one("account.move.line", readonly=True)
    move_id = fields.Many2one("account.move", string="Document", readonly=True)
    company_id = fields.Many2one("res.company", readonly=True)
    currency_id = fields.Many2one("res.currency", readonly=True)
    partner_id = fields.Many2one("res.partner", readonly=True)
    date = fields.Date(readonly=True)
    tax_id = fields.Many2one("account.tax", readonly=True)
    tax_group_id = fields.Many2one("account.tax.group", readonly=True)
    type_tax_use = fields.Selection(
        [("sale", "Output Tax (Sales)"), ("purchase", "Input Tax (Purchases)"), ("none", "Other")],
        string="Tax Type",
        readonly=True,
    )
    base_amount = fields.Monetary(string="Tax Base", readonly=True)
    tax_amount = fields.Monetary(
        string="Tax",
        readonly=True,
        help="Credit minus debit on the tax account: output tax positive, input tax negative; "
        "the total is the net tax payable.",
    )

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(
            f"""
            CREATE VIEW {self._table} AS (
                SELECT aml.id AS id,
                       aml.id AS move_line_id,
                       aml.move_id,
                       aml.company_id,
                       aml.company_currency_id AS currency_id,
                       aml.partner_id,
                       aml.date,
                       aml.tax_line_id AS tax_id,
                       tax.tax_group_id,
                       tax.type_tax_use,
                       SIGN(-aml.balance) * ABS(aml.tax_base_amount) AS base_amount,
                       -aml.balance AS tax_amount
                  FROM account_move_line aml
                  JOIN account_tax tax ON tax.id = aml.tax_line_id
                 WHERE aml.parent_state = 'posted'
            )
            """
        )

    def action_open_document(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "res_model": "account.move",
            "res_id": self.move_id.id,
            "view_mode": "form",
        }
