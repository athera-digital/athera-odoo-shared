from odoo import api, fields, models
from odoo.exceptions import ValidationError


class ProductTemplate(models.Model):
    _inherit = "product.template"

    athera_recurring = fields.Boolean(
        string="Recurring Product", help="Invoiced once per period on subscriptions instead of once."
    )
    athera_recurring_price_ids = fields.One2many("athera.recurring.price", "product_tmpl_id", string="Recurring Prices")

    @api.constrains("athera_recurring", "type", "invoice_policy")
    def _check_athera_recurring_policy(self):
        for product in self:
            if product.athera_recurring and product.type == "consu" and product.invoice_policy != "order":
                raise ValidationError(
                    self.env._("Recurring goods must be invoiced on ordered quantities (%s).", product.display_name)
                )

    def _athera_plan_price(self, plan, currency, company, date):
        """Price of one period of `plan` in `currency`, or None when the product has no price for it."""
        self.ensure_one()
        line = self.athera_recurring_price_ids.filtered(lambda p: p.plan_id == plan)[:1]
        if not line:
            return None
        return line.currency_id._convert(line.price, currency, company, date)
