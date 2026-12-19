from odoo import fields, models


class AccountMove(models.Model):
    _inherit = "account.move"

    athera_allocation_date_to = fields.Date(
        string="Allocated Fiscal Year End",
        copy=False,
        index="btree_not_null",
        readonly=True,
        help="Set on the year-end earnings allocation entry: last day of the fiscal year it allocates.",
    )
