from odoo import api, fields, models


class SaleOrderLine(models.Model):
    _inherit = "sale.order.line"

    athera_is_recurring = fields.Boolean(
        string="Recurring", compute="_compute_athera_is_recurring", store=True, help="Invoiced once per period."
    )

    @api.depends("product_id.athera_recurring", "order_id.athera_plan_id", "display_type", "is_downpayment")
    def _compute_athera_is_recurring(self):
        for line in self:
            line.athera_is_recurring = bool(
                line.order_id.athera_plan_id
                and line.product_id.athera_recurring
                and not line.display_type
                and not line.is_downpayment
            )

    @api.depends("athera_is_recurring")
    def _compute_qty_to_invoice(self):
        # Recurring lines are invoiced per period by the subscription, never by the CE "Create Invoice" button.
        super()._compute_qty_to_invoice()
        self.filtered("athera_is_recurring").qty_to_invoice = 0

    @api.depends("order_id.athera_plan_id")
    def _compute_price_unit(self):
        return super()._compute_price_unit()

    def _get_display_price(self):
        if self.athera_is_recurring:
            price = self.product_id.product_tmpl_id._athera_plan_price(
                self.order_id.athera_plan_id,
                self.currency_id or self.order_id.company_id.currency_id,
                self.order_id.company_id or self.env.company,
                fields.Date.context_today(self),
            )
            if price is not None:
                return price
        return super()._get_display_price()
