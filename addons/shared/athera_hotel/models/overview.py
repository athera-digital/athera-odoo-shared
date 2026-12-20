from datetime import timedelta

from odoo import api, fields, models

FIGURES = (
    "arrivals_today",
    "departures_today",
    "in_house",
    "occupancy_today",
    "occupancy_month",
    "adr_month",
    "revpar_month",
    "room_revenue_month",
    "city_ledger_open",
)


class AtheraHotelOverview(models.Model):
    """Front-office card per company (the Hotel app home)."""

    _name = "athera.hotel.overview"
    _description = "Hotel Overview"
    _order = "company_id"

    company_id = fields.Many2one("res.company", required=True, ondelete="cascade", readonly=True)
    currency_id = fields.Many2one(related="company_id.currency_id")
    hotel_date = fields.Date(related="company_id.athera_hotel_date")
    arrivals_today = fields.Integer(string="Arrivals", compute="_compute_figures")
    departures_today = fields.Integer(string="Departures", compute="_compute_figures")
    in_house = fields.Integer(string="In House", compute="_compute_figures")
    free_tonight = fields.Text(string="Free Rooms Tonight", compute="_compute_figures")
    occupancy_today = fields.Float(string="Occupancy Tonight (%)", compute="_compute_figures")
    dirty_rooms = fields.Integer(string="Dirty Rooms", compute="_compute_figures")
    apoa_pending = fields.Integer(string="Foreign Guests Not Reported", compute="_compute_figures")
    occupancy_month = fields.Float(string="Occupancy This Month (%)", compute="_compute_figures")
    adr_month = fields.Monetary(string="ADR This Month", compute="_compute_figures")
    revpar_month = fields.Monetary(string="RevPAR This Month", compute="_compute_figures")
    room_revenue_month = fields.Monetary(string="Room Revenue This Month", compute="_compute_figures")
    city_ledger_open = fields.Monetary(string="Open City Ledger", compute="_compute_figures")

    _company_unique = models.Constraint("UNIQUE(company_id)", "One overview per company.")

    @api.model
    def stats(self, company, date_from, date_to):
        """Occupancy %, ADR and RevPAR over [date_from, date_to) from the daily view (exact ratios of sums)."""
        self.env.flush_all()
        [[available, sold, revenue]] = (
            self.env["athera.hotel.daily"]
            .sudo()
            ._read_group(
                [("company_id", "=", company.id), ("date", ">=", date_from), ("date", "<", date_to)],
                [],
                ["rooms_available:sum", "rooms_sold:sum", "revenue:sum"],
            )
        )
        available, sold, revenue = available or 0, sold or 0, revenue or 0.0
        return {
            "rooms_available": available,
            "rooms_sold": sold,
            "revenue": revenue,
            "occupancy": 100.0 * sold / available if available else 0.0,
            "adr": revenue / sold if sold else 0.0,
            "revpar": revenue / available if available else 0.0,
        }

    def _compute_figures(self):
        Stay = self.env["athera.hotel.stay"].sudo()
        Room = self.env["athera.hotel.room"].sudo()
        for rec in self:
            company = rec.company_id
            today = company.athera_hotel_date or fields.Date.context_today(rec)
            domain = [("company_id", "=", company.id)]
            rec.arrivals_today = Stay.search_count([*domain, ("state", "=", "confirmed"), ("arrival", "=", today)])
            rec.departures_today = Stay.search_count(
                [*domain, ("state", "=", "checked_in"), ("departure", "<=", today)]
            )
            rec.in_house = Stay.search_count([*domain, ("state", "=", "checked_in")])
            types = Room.search(domain).room_type_id
            rec.free_tonight = "\n".join(
                f"{tmpl.name}: {max(tmpl._athera_free_rooms(today, today + timedelta(days=1)), 0)}" for tmpl in types
            )
            tonight = self.stats(company, today, today + timedelta(days=1))
            rec.occupancy_today = tonight["occupancy"]
            rec.dirty_rooms = Room.search_count([*domain, ("hk_status", "=", "dirty")])
            rec.apoa_pending = Stay.search_count(
                [
                    *domain,
                    ("is_foreign", "=", True),
                    ("state", "in", ("checked_in", "checked_out")),
                    ("apoa_reported_date", "=", False),
                ]
            )
            month_start = today.replace(day=1)
            month = self.stats(company, month_start, today + timedelta(days=1))
            rec.occupancy_month = month["occupancy"]
            rec.adr_month = month["adr"]
            rec.revpar_month = month["revpar"]
            rec.room_revenue_month = month["revenue"]
            orders = (
                self.env["sale.order"].sudo().search([*domain, ("athera_is_hotel", "=", True), ("state", "=", "sale")])
            )
            rec.city_ledger_open = sum(
                orders.filtered("athera_city_ledger")
                .invoice_ids.filtered(lambda m: m.state == "posted")
                .mapped("amount_residual_signed")
            )

    @api.model
    def action_open(self):
        companies = self.env.companies
        existing = self.sudo().search([("company_id", "in", companies.ids)]).company_id
        self.sudo().create([{"company_id": c.id} for c in companies - existing])
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Front Office"),
            "res_model": self._name,
            "view_mode": "kanban",
            "domain": [("company_id", "in", companies.ids)],
            "context": {"create": False},
        }

    def overview_figures(self):
        """Key figures per company, for Insight."""
        return [{"company_id": rec.company_id.id, **{key: rec[key] for key in FIGURES}} for rec in self]
