from odoo import api, fields, models

WORK_TYPES = [
    ("harvest", "Harvest"),
    ("fertilise", "Fertilising"),
    ("spray", "Spraying"),
    ("circle", "Circle Weeding (piringan)"),
    ("prune", "Pruning"),
    ("census", "Census"),
    ("plant", "Planting"),
    ("other", "Other"),
]
UNITS = [("kg", "kg"), ("bunch", "Bunches (janjang)"), ("qty", "Quantity")]


class AtheraPlantationRate(models.Model):
    """Piece-rate rule (premi / borongan) per crop and work type."""

    _name = "athera.plantation.rate"
    _description = "Piece-rate Rule"
    _order = "crop_id, work_type"

    name = fields.Char(compute="_compute_name", store=True)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one("res.company", required=True, default=lambda self: self.env.company)
    currency_id = fields.Many2one(related="company_id.currency_id")
    crop_id = fields.Many2one("athera.plantation.crop", required=True)
    work_type = fields.Selection(WORK_TYPES, required=True, default="harvest")
    unit = fields.Selection(UNITS, required=True, default="kg")
    basis = fields.Float(digits=(16, 2), help="Output per day that earns the full daily wage.")
    daily_wage = fields.Monetary(help="Paid when the basis is met; below it, pro rata. 0 when the contract pays it.")
    rate = fields.Monetary(string="Rate above Basis", help="Per unit above the basis, up to twice the basis.")
    rate2 = fields.Monetary(string="Rate above 2× Basis", help="Per unit above twice the basis; empty = same rate.")
    penalty_unripe = fields.Monetary(string="Penalty per Unripe Bunch")
    penalty_stalk = fields.Monetary(string="Penalty per Long Stalk")

    _rule_unique = models.Constraint(
        "UNIQUE(company_id, crop_id, work_type)", "One piece-rate rule per crop and work type."
    )

    @api.depends("crop_id", "work_type")
    def _compute_name(self):
        types = dict(self._fields["work_type"]._description_selection(self.env))
        for rec in self:
            rec.name = f"{rec.crop_id.name or ''} · {types.get(rec.work_type, '')}"

    def _pay(self, qty, unripe=0, stalk=0):
        """(daily wage part, premium part, penalty) for one worker-day."""
        self.ensure_one()
        if self.basis > 0 and qty < self.basis:
            wage = self.daily_wage * qty / self.basis
            premium = 0.0
        else:
            wage = self.daily_wage
            over = max(qty - self.basis, 0.0)
            first = min(over, self.basis) if self.basis > 0 else over
            second = over - first
            premium = first * self.rate + second * (self.rate2 or self.rate)
        penalty = unripe * self.penalty_unripe + stalk * self.penalty_stalk
        currency = self.company_id.currency_id
        return currency.round(wage), currency.round(premium), currency.round(penalty)


class AtheraPlantationWage(models.Model):
    """One worker-day of piece-rate pay, from a confirmed harvest sheet or a finished work order."""

    _name = "athera.plantation.wage"
    _description = "Piece-rate Pay"
    _order = "date desc, employee_id"

    company_id = fields.Many2one("res.company", required=True, index=True)
    currency_id = fields.Many2one(related="company_id.currency_id")
    date = fields.Date(required=True, index=True)
    employee_id = fields.Many2one("hr.employee", required=True, index=True)
    sheet_id = fields.Many2one("athera.plantation.harvest", ondelete="cascade", index=True)
    work_id = fields.Many2one("athera.plantation.work", ondelete="cascade", index=True)
    rate_id = fields.Many2one("athera.plantation.rate", required=True, ondelete="restrict")
    work_type = fields.Selection(related="rate_id.work_type", store=True)
    quantity = fields.Float(digits=(16, 2))
    basis = fields.Float(digits=(16, 2))
    wage = fields.Monetary(string="Daily Wage")
    premium = fields.Monetary()
    penalty = fields.Monetary()
    total = fields.Monetary(compute="_compute_total", store=True)

    @api.depends("wage", "premium", "penalty")
    def _compute_total(self):
        for rec in self:
            rec.total = rec.wage + rec.premium - rec.penalty
