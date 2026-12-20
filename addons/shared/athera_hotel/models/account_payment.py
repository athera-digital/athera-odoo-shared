from odoo import fields, models


class AccountPayment(models.Model):
    _inherit = "account.payment"

    athera_hotel_order_id = fields.Many2one(
        "sale.order", string="Hotel Reservation", index="btree_not_null", copy=False, readonly=True
    )
