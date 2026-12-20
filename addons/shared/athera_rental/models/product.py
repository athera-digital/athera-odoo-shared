import math

from odoo import api, fields, models

HOURS = {"hour": 1, "day": 24, "week": 168, "month": 720}  # a rental month = 30 days


class AtheraRentalPrice(models.Model):
    _name = "athera.rental.price"
    _description = "Rental Price"
    _order = "product_tmpl_id, hours"

    product_tmpl_id = fields.Many2one(
        "product.template", string="Product", required=True, ondelete="cascade", index=True
    )
    company_id = fields.Many2one(related="product_tmpl_id.company_id", store=True)
    duration = fields.Integer(default=1, required=True)
    unit = fields.Selection(
        [("hour", "Hours"), ("day", "Days"), ("week", "Weeks"), ("month", "Months (30 days)")],
        default="day",
        required=True,
    )
    hours = fields.Integer(compute="_compute_hours", store=True)
    currency_id = fields.Many2one("res.currency", required=True, default=lambda self: self.env.company.currency_id)
    price = fields.Monetary(required=True, help="Price for this duration, per unit, before taxes.")

    _duration_positive = models.Constraint("CHECK(duration > 0)", "The duration must be at least 1.")

    @api.depends("duration", "unit")
    def _compute_hours(self):
        for rec in self:
            rec.hours = rec.duration * HOURS[rec.unit]

    @api.depends("duration", "unit")
    def _compute_display_name(self):
        units = dict(self._fields["unit"]._description_selection(self.env))
        for rec in self:
            rec.display_name = f"{rec.duration} {units.get(rec.unit, '')}"


class ProductTemplate(models.Model):
    _inherit = "product.template"

    athera_rent_ok = fields.Boolean(string="Can Be Rented")
    athera_rental_price_ids = fields.One2many("athera.rental.price", "product_tmpl_id", string="Rental Prices")
    athera_preparation_hours = fields.Float(
        string="Preparation Time (hours)", help="Units stay blocked this long after each return (cleaning, checks)."
    )
    athera_late_fee_day = fields.Monetary(string="Late Fee per Day", help="Empty: the price of one day.")
    athera_late_fee_hour = fields.Monetary(string="Late Fee per Hour", help="Empty: the price of one hour.")
    athera_deposit = fields.Monetary(string="Security Deposit per Unit")
    athera_rental_order_count = fields.Integer(compute="_compute_athera_rental_order_count", string="Rentals")

    def _compute_athera_rental_order_count(self):
        counts = dict(
            self.env["sale.order.line"]._read_group(
                [
                    ("product_template_id", "in", self.ids),
                    ("order_id.athera_is_rental", "=", True),
                    ("state", "=", "sale"),
                ],
                ["product_template_id"],
                ["order_id:count_distinct"],
            )
        )
        for product in self:
            product.athera_rental_order_count = counts.get(product, 0)

    def action_view_athera_rentals(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id("athera_rental.action_rental_orders")
        action["domain"] = [("athera_is_rental", "=", True), ("order_line.product_template_id", "=", self.id)]
        action["context"] = {}
        return action

    def _athera_rental_hours_price(self, hours, currency, company, date):
        """Price per unit of `hours` hours: cheapest combination of the price lines that covers them.

        Returns (price, [(price line, count), ...]). Without price lines the sales price counts per day.
        """
        self.ensure_one()
        lines = self.athera_rental_price_ids
        hours = max(1, math.ceil(hours))
        if not lines:
            days = math.ceil(hours / 24)
            price = self.currency_id._convert(self.list_price, currency, company, date) * days
            return price, []
        items = [(line, line.hours, line.currency_id._convert(line.price, currency, company, date)) for line in lines]
        # Unbounded "cover at least `hours`" knapsack, by the hour.
        best = [0.0] + [math.inf] * hours
        choice = [None] * (hours + 1)
        for h in range(1, hours + 1):
            for index, (_line, size, price) in enumerate(items):
                cost = best[max(0, h - size)] + price
                if cost < best[h] - 1e-9:
                    best[h], choice[h] = cost, index
        counts, h = {}, hours
        while h > 0:
            line, size, _price = items[choice[h]]
            counts[line] = counts.get(line, 0) + 1
            h = max(0, h - size)
        breakdown = sorted(counts.items(), key=lambda item: -item[0].hours)
        return currency.round(best[hours]), breakdown

    def _athera_unit_fee(self, unit, currency, company, date):
        """Late fee for one hour or one day."""
        self.ensure_one()
        fixed = self.athera_late_fee_hour if unit == "hour" else self.athera_late_fee_day
        if fixed:
            return self.currency_id._convert(fixed, currency, company, date)
        if unit == "hour" and not self.athera_rental_price_ids.filtered(lambda line: line.hours == 1):
            return currency.round(self._athera_unit_fee("day", currency, company, date) / 24)
        return self._athera_rental_hours_price(HOURS[unit], currency, company, date)[0]
