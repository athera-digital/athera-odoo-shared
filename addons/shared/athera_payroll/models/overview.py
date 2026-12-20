from odoo import api, fields, models

FIGURES = ("period", "employees_paid", "gross", "net", "employer_cost", "unpaid_count")


class AtheraPayrollOverview(models.Model):
    """One card per company: the last confirmed monthly run."""

    _name = "athera.payroll.overview"
    _description = "Payroll Overview"
    _order = "company_id"

    company_id = fields.Many2one("res.company", required=True, ondelete="cascade", readonly=True)
    currency_id = fields.Many2one(related="company_id.currency_id")
    run_id = fields.Many2one("athera.payroll.run", string="Last Run", compute="_compute_figures")
    period = fields.Date(compute="_compute_figures")
    employees_paid = fields.Integer(compute="_compute_figures")
    gross = fields.Monetary(compute="_compute_figures")
    net = fields.Monetary(string="Net Pay", compute="_compute_figures")
    employer_cost = fields.Monetary(compute="_compute_figures")
    unpaid_count = fields.Integer(string="Payslips Not Paid", compute="_compute_figures")

    _company_unique = models.Constraint("UNIQUE(company_id)", "One overview per company.")

    def _compute_figures(self):
        Run = self.env["athera.payroll.run"]
        for rec in self:
            run = Run.search(
                [
                    ("company_id", "=", rec.company_id.id),
                    ("run_type", "=", "monthly"),
                    ("state", "in", ("confirmed", "paid")),
                ],
                order="date_from desc, id desc",
                limit=1,
            )
            rec.run_id = run
            rec.period = run.date_from
            rec.employees_paid = run.slip_count
            rec.gross = run.gross
            rec.net = run.net
            rec.employer_cost = run.employer_cost
            rec.unpaid_count = self.env["athera.payslip"].search_count(
                [("company_id", "=", rec.company_id.id), ("state", "=", "confirmed")]
            )

    @api.model
    def action_open(self):
        companies = self.env.companies
        existing = self.sudo().search([("company_id", "in", companies.ids)]).company_id
        self.sudo().create([{"company_id": c.id} for c in companies - existing])
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Payroll by Company"),
            "res_model": self._name,
            "view_mode": "kanban",
            "domain": [("company_id", "in", companies.ids)],
            "context": {"create": False},
        }

    def action_open_run(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "res_model": "athera.payroll.run",
            "res_id": self.run_id.id,
            "view_mode": "form",
        }

    def _athera_figures(self):
        """Figure names for Insight; localisations add theirs."""
        return list(FIGURES)

    def overview_figures(self):
        """Key figures per company for Insight (no names)."""
        return [{"company_id": rec.company_id.id, **{key: rec[key] for key in rec._athera_figures()}} for rec in self]
