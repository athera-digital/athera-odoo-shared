from datetime import timedelta

from odoo import api, fields, models

FIGURES = (
    "kg_today",
    "kg_month",
    "ton_per_ha",
    "cost_per_kg",
    "bought_kg_month",
    "bought_amount_month",
    "shrink_pct_month",
    "tbm_balance",
)


class AtheraPlantationOverview(models.Model):
    """Estate card per company (the Plantation app home)."""

    _name = "athera.plantation.overview"
    _description = "Plantation Overview"
    _order = "company_id"

    company_id = fields.Many2one("res.company", required=True, ondelete="cascade", readonly=True)
    currency_id = fields.Many2one(related="company_id.currency_id")
    estate = fields.Char(related="company_id.athera_plt_estate")
    kg_today = fields.Float(string="Harvest Today (kg)", compute="_compute_figures", digits=(16, 0))
    kg_month = fields.Float(string="Harvest This Month (kg)", compute="_compute_figures", digits=(16, 0))
    ton_per_ha = fields.Float(string="Ton per ha (12 months)", compute="_compute_figures", digits=(16, 2))
    cost_per_kg = fields.Monetary(string="Cost per kg This Month", compute="_compute_figures")
    bought_kg_month = fields.Float(string="Bought from Farmers (kg)", compute="_compute_figures", digits=(16, 0))
    bought_amount_month = fields.Monetary(string="Bought from Farmers", compute="_compute_figures")
    trips_month = fields.Integer(string="Trips to Mill", compute="_compute_figures")
    shrink_pct_month = fields.Float(string="Shrink This Month (%)", compute="_compute_figures", digits=(16, 2))
    sheets_open = fields.Integer(string="Harvest Sheets to Confirm", compute="_compute_figures")
    tickets_unbilled = fields.Integer(string="Tickets Not Billed", compute="_compute_figures")
    tbm_balance = fields.Monetary(string="Immature Plantations (TBM)", compute="_compute_figures")

    _company_unique = models.Constraint("UNIQUE(company_id)", "One overview per company.")

    def _compute_figures(self):
        Line = self.env["athera.plantation.harvest.line"].sudo()
        Ticket = self.env["athera.plantation.ticket"].sudo()
        Block = self.env["athera.plantation.block"].sudo()
        today = fields.Date.context_today(self)
        month_start = today.replace(day=1)
        month_start_dt = fields.Datetime.to_datetime(month_start)
        for rec in self:
            company = rec.company_id
            done = [("company_id", "=", company.id), ("state", "=", "done")]

            def kg(date_from, date_to, done=done):
                [[total]] = Line._read_group(
                    [*done, ("date", ">=", date_from), ("date", "<=", date_to)], [], ["total_kg:sum"]
                )
                return total or 0.0

            rec.kg_today = kg(today, today)
            rec.kg_month = kg(month_start, today)
            blocks = Block.search([("company_id", "=", company.id), ("state", "=", "tm")])
            area = sum(blocks.mapped("area"))
            rec.ton_per_ha = kg(today - timedelta(days=365), today) / 1000.0 / area if area else 0.0
            all_blocks = Block.search([("company_id", "=", company.id)])
            cost = sum(all_blocks._cost(month_start, today).values())
            rec.cost_per_kg = cost / rec.kg_month if rec.kg_month else 0.0
            bought = Ticket.search([*done, ("direction", "=", "in"), ("date", ">=", month_start_dt)])
            rec.bought_kg_month = sum(bought.mapped("net_final"))
            rec.bought_amount_month = sum(bought.mapped("amount"))
            trips = Ticket.search([*done, ("direction", "=", "out"), ("date", ">=", month_start_dt)])
            rec.trips_month = len(trips)
            weighed = trips.filtered("mill_net")
            net = sum(weighed.mapped("net_final"))
            rec.shrink_pct_month = 100.0 * sum(weighed.mapped("shrink_kg")) / net if net else 0.0
            rec.sheets_open = (
                self.env["athera.plantation.harvest"]
                .sudo()
                .search_count([("company_id", "=", company.id), ("state", "=", "draft")])
            )
            rec.tickets_unbilled = Ticket.search_count([*done, ("direction", "=", "in"), ("billed", "=", False)])
            rec.tbm_balance = sum(all_blocks.filtered(lambda b: b.state == "tbm").mapped("tbm_balance"))

    @api.model
    def action_open(self):
        companies = self.env.companies
        existing = self.sudo().search([("company_id", "in", companies.ids)]).company_id
        self.sudo().create([{"company_id": c.id} for c in companies - existing])
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Estate Overview"),
            "res_model": self._name,
            "view_mode": "kanban",
            "domain": [("company_id", "in", companies.ids)],
            "context": {"create": False},
        }

    def overview_figures(self):
        """Key figures per company, for Insight."""
        return [{"company_id": rec.company_id.id, **{key: rec[key] for key in FIGURES}} for rec in self]
