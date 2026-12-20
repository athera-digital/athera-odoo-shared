from datetime import datetime, timedelta

import pytz

from odoo import api, fields, models

FIGURES = (
    "active_count",
    "pickup_today",
    "return_today",
    "late_count",
    "utilisation_month",
    "revenue_month",
    "deposit_held",
)


class AtheraRentalOverview(models.Model):
    """One card per company on the Rental overview."""

    _name = "athera.rental.overview"
    _description = "Rental Overview"
    _order = "company_id"

    company_id = fields.Many2one("res.company", required=True, ondelete="cascade", readonly=True)
    currency_id = fields.Many2one(related="company_id.currency_id")
    active_count = fields.Integer(string="Active Rentals", compute="_compute_figures")
    pickup_today = fields.Integer(string="Pick-ups Today", compute="_compute_figures")
    return_today = fields.Integer(string="Returns Today", compute="_compute_figures")
    late_count = fields.Integer(string="Late", compute="_compute_figures")
    utilisation_month = fields.Float(string="Utilisation This Month (%)", compute="_compute_figures")
    revenue_month = fields.Monetary(string="Rental Revenue This Month", compute="_compute_figures")
    deposit_held = fields.Monetary(string="Deposits Held", compute="_compute_figures")

    _company_unique = models.Constraint("UNIQUE(company_id)", "One overview per company.")

    def _day_bounds(self):
        """Today in the user's time zone (Asia/Jakarta by default), as naive UTC datetimes."""
        zone = pytz.timezone(self.env.user.tz or "Asia/Jakarta")
        local = datetime.now(zone).replace(hour=0, minute=0, second=0, microsecond=0)
        begin = local.astimezone(pytz.utc).replace(tzinfo=None)
        month = local.replace(day=1).astimezone(pytz.utc).replace(tzinfo=None)
        return begin, begin + timedelta(days=1), month

    def _compute_figures(self):
        Order = self.env["sale.order"]
        Line = self.env["sale.order.line"]
        begin, end, month_start = self._day_bounds()
        now = fields.Datetime.now()
        for rec in self:
            company = [("company_id", "=", rec.company_id.id), ("athera_is_rental", "=", True), ("state", "=", "sale")]
            rec.active_count = Order.search_count(
                [*company, ("athera_rental_status", "in", ("booked", "picked", "late"))]
            )
            rec.pickup_today = Order.search_count(
                [
                    *company,
                    ("athera_rental_status", "=", "booked"),
                    ("athera_pickup_date", ">=", begin),
                    ("athera_pickup_date", "<", end),
                ]
            )
            rec.return_today = Order.search_count(
                [
                    *company,
                    ("athera_rental_status", "in", ("picked", "late")),
                    ("athera_return_date", ">=", begin),
                    ("athera_return_date", "<", end),
                ]
            )
            rec.late_count = Order.search_count([*company, ("athera_rental_status", "=", "late")])
            lines = Line.search(
                [
                    ("order_id.company_id", "=", rec.company_id.id),
                    ("athera_is_rental", "=", True),
                    ("state", "=", "sale"),
                    ("order_id.athera_pickup_date", "<", now),
                    ("order_id.athera_return_date", ">", month_start),
                ]
            )
            used = sum(
                line.product_uom_qty
                * (
                    min(line.order_id.athera_return_date, now) - max(line.order_id.athera_pickup_date, month_start)
                ).total_seconds()
                for line in lines
            )
            units = sum(
                lines.filtered(lambda line, product=product: line.product_id == product)[:1]._athera_total_units()
                for product in lines.product_id
            )
            elapsed = (now - month_start).total_seconds()
            rec.utilisation_month = 100.0 * used / (units * elapsed) if units and elapsed > 0 else 0.0
            [[revenue]] = Line._read_group(
                [
                    ("order_id.company_id", "=", rec.company_id.id),
                    ("order_id.athera_is_rental", "=", True),
                    ("state", "=", "sale"),
                    ("athera_rental_kind", "!=", "deposit"),
                    ("order_id.date_order", ">=", month_start),
                ],
                [],
                ["price_subtotal:sum"],
            )
            rec.revenue_month = revenue or 0.0
            held = Order.search([*company, ("athera_deposit_refund_id", "=", False), ("athera_deposit_amount", ">", 0)])
            rec.deposit_held = sum(
                sum(
                    line.price_subtotal
                    for line in order.order_line.filtered(lambda line: line.athera_rental_kind == "deposit")
                    if line.qty_invoiced
                )
                for order in held
            )

    @api.model
    def action_open(self):
        companies = self.env.companies
        existing = self.sudo().search([("company_id", "in", companies.ids)]).company_id
        self.sudo().create([{"company_id": c.id} for c in companies - existing])
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Rental by Company"),
            "res_model": self._name,
            "view_mode": "kanban",
            "domain": [("company_id", "in", companies.ids)],
            "context": {"create": False},
        }

    def overview_figures(self):
        """Key figures per company, for Insight."""
        return [{"company_id": rec.company_id.id, **{key: rec[key] for key in FIGURES}} for rec in self]
