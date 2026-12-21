from odoo import api, fields, models


class SaleOrderLine(models.Model):
    _inherit = "sale.order.line"

    def _get_display_price(self):
        order = self.order_id
        if self.athera_is_rental and self.athera_is_recurring and order.athera_rental_contract:
            price = self.product_id.product_tmpl_id._athera_plan_price(
                order.athera_plan_id,
                self.currency_id or order.company_id.currency_id,
                order.company_id or self.env.company,
                fields.Date.context_today(self),
            )
            if price is not None:
                return price
        return super()._get_display_price()

    @api.depends("athera_is_recurring", "athera_is_rental")
    def _compute_qty_to_invoice(self):
        super()._compute_qty_to_invoice()
        self.filtered(lambda line: line.athera_is_recurring).qty_to_invoice = 0

    @api.depends("order_id.athera_rental_contract")
    def _compute_athera_price_breakdown(self):
        super()._compute_athera_price_breakdown()
        self.filtered("order_id.athera_rental_contract").athera_price_breakdown = False

    def _action_launch_stock_rule(self, **kwargs):
        # A renewal of a rental contract only invoices: the units stay out on the original order.
        renewals = self.filtered(lambda line: line.order_id.athera_origin_id.athera_rental_contract)
        return super(SaleOrderLine, self - renewals)._action_launch_stock_rule(**kwargs)
