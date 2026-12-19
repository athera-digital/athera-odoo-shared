from odoo import fields, models, tools

BUCKETS = [
    ("not_due", "Not Due"),
    ("1_30", "1-30 Days"),
    ("31_60", "31-60 Days"),
    ("61_90", "61-90 Days"),
    ("91_120", "91-120 Days"),
    ("over_120", "Over 120 Days"),
]


class AtheraFinanceAged(models.Model):
    """Open receivable and payable journal items, aged by due date as of today."""

    _name = "athera.finance.aged"
    _description = "Aged Receivable and Payable"
    _auto = False
    _order = "partner_id, date_maturity, id"

    move_line_id = fields.Many2one("account.move.line", readonly=True)
    move_id = fields.Many2one("account.move", string="Document", readonly=True)
    company_id = fields.Many2one("res.company", readonly=True)
    currency_id = fields.Many2one("res.currency", readonly=True)
    partner_id = fields.Many2one("res.partner", readonly=True)
    account_id = fields.Many2one("account.account", readonly=True)
    kind = fields.Selection([("receivable", "Receivable"), ("payable", "Payable")], readonly=True)
    date = fields.Date(readonly=True)
    date_maturity = fields.Date(string="Due Date", readonly=True)
    days_overdue = fields.Integer(readonly=True, aggregator="max")
    bucket = fields.Selection(BUCKETS, readonly=True)
    amount = fields.Monetary(string="Open Amount", readonly=True)
    amount_not_due = fields.Monetary(string="Not Due", readonly=True)
    amount_1_30 = fields.Monetary(string="1-30", readonly=True)
    amount_31_60 = fields.Monetary(string="31-60", readonly=True)
    amount_61_90 = fields.Monetary(string="61-90", readonly=True)
    amount_91_120 = fields.Monetary(string="91-120", readonly=True)
    amount_over_120 = fields.Monetary(string="Over 120", readonly=True)

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        days = "(CURRENT_DATE - COALESCE(aml.date_maturity, aml.date))"
        bucket = f"""CASE WHEN {days} <= 0 THEN 'not_due' WHEN {days} <= 30 THEN '1_30' WHEN {days} <= 60 THEN '31_60'
                     WHEN {days} <= 90 THEN '61_90' WHEN {days} <= 120 THEN '91_120' ELSE 'over_120' END"""
        # Receivable: what customers owe (residual as is); payable: what we owe (sign flipped), both positive when open.
        amount = (
            "CASE WHEN acc.account_type = 'asset_receivable' THEN aml.amount_residual ELSE -aml.amount_residual END"
        )
        columns = ",\n".join(
            f"CASE WHEN ({bucket}) = '{key}' THEN {amount} ELSE 0 END AS amount_{key}" for key, _label in BUCKETS
        )
        self.env.cr.execute(
            f"""
            CREATE VIEW {self._table} AS (
                SELECT aml.id AS id,
                       aml.id AS move_line_id,
                       aml.move_id,
                       aml.company_id,
                       aml.company_currency_id AS currency_id,
                       aml.partner_id,
                       aml.account_id,
                       CASE WHEN acc.account_type = 'asset_receivable' THEN 'receivable' ELSE 'payable' END AS kind,
                       aml.date,
                       aml.date_maturity,
                       GREATEST({days}, 0) AS days_overdue,
                       {bucket} AS bucket,
                       {amount} AS amount,
                       {columns}
                  FROM account_move_line aml
                  JOIN account_account acc ON acc.id = aml.account_id
                 WHERE aml.parent_state = 'posted'
                   AND acc.account_type IN ('asset_receivable', 'liability_payable')
                   AND NOT aml.reconciled
                   AND aml.amount_residual != 0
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
