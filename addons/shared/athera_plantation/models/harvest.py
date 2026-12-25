from collections import defaultdict

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

STATES = [("draft", "Draft"), ("done", "Confirmed"), ("cancel", "Cancelled")]


class AtheraPlantationHarvest(models.Model):
    """Daily harvest sheet of one mandor (Buku Kerja Mandor - panen)."""

    _name = "athera.plantation.harvest"
    _description = "Harvest Sheet"
    _inherit = ["mail.thread"]
    _order = "date desc, id desc"
    _check_company_auto = True

    name = fields.Char(compute="_compute_name", store=True)
    company_id = fields.Many2one("res.company", required=True, default=lambda self: self.env.company, readonly=True)
    currency_id = fields.Many2one(related="company_id.currency_id")
    date = fields.Date(required=True, default=fields.Date.context_today, tracking=True)
    mandor_id = fields.Many2one("hr.employee", required=True, check_company=True, tracking=True)
    mandor_user_id = fields.Many2one(related="mandor_id.user_id", store=True, string="Mandor User")
    state = fields.Selection(STATES, default="draft", required=True, readonly=True, tracking=True, copy=False)
    line_ids = fields.One2many("athera.plantation.harvest.line", "sheet_id", string="Lines", copy=True)
    picking_id = fields.Many2one("stock.picking", string="Receipt", readonly=True, copy=False)
    return_picking_id = fields.Many2one("stock.picking", string="Reversal", readonly=True, copy=False)
    wage_ids = fields.One2many("athera.plantation.wage", "sheet_id", string="Piece-rate Pay", readonly=True)
    total_kg = fields.Float(string="Total kg", compute="_compute_totals", store=True, digits=(16, 0))
    total_bunches = fields.Integer(string="Total Bunches", compute="_compute_totals", store=True)
    total_pay = fields.Monetary(
        string="Piece-rate Total", compute="_compute_pay", groups="athera_plantation.group_manager"
    )
    note = fields.Text()

    _mandor_day_unique = models.Constraint(
        "UNIQUE(company_id, mandor_id, date)", "One harvest sheet per mandor per day."
    )

    @api.depends("mandor_id", "date")
    def _compute_name(self):
        for rec in self:
            rec.name = f"{rec.mandor_id.name or ''} · {rec.date or ''}"

    @api.depends("line_ids.total_kg", "line_ids.bunches")
    def _compute_totals(self):
        for rec in self:
            rec.total_kg = sum(rec.line_ids.mapped("total_kg"))
            rec.total_bunches = sum(rec.line_ids.mapped("bunches"))

    def _compute_pay(self):
        for rec in self:
            rec.total_pay = sum(rec.wage_ids.mapped("total"))

    # Security audit 2026-12-26: `state` moves only through the actions, which write it with sudo.
    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su and (
            any(vals.get("state", "draft") != "draft" for vals in vals_list)
            or self.env.context.get("default_state", "draft") != "draft"
        ):
            raise AccessError(self.env._("The status is changed by the action buttons only."))
        return super().create(vals_list)

    def write(self, vals):
        if "state" in vals and not self.env.su:
            raise AccessError(self.env._("The status is changed by the action buttons only."))
        return super().write(vals)

    def _check_manager(self):
        if not self.env.user.has_group("athera_plantation.group_manager"):
            raise UserError(self.env._("Only a plantation manager can confirm or cancel a harvest sheet."))

    def action_confirm(self):
        self._check_manager()
        for rec in self.filtered(lambda r: r.state == "draft"):
            if not rec.line_ids:
                raise UserError(self.env._("Add the harvest of the workers first."))
            for line in rec.line_ids:
                if line.block_id.state != "tm":
                    raise UserError(self.env._("Block %s is not mature (TM).", line.block_id.code))
                if not line.block_id.crop_id.product_id:
                    raise UserError(self.env._("Crop %s has no crop product.", line.block_id.crop_id.name))
                if line.total_kg <= 0:
                    raise UserError(self.env._("Enter the kg (or bunches with an average bunch weight) of each line."))
            per_block = defaultdict(float)
            for line in rec.line_ids:
                per_block[line.block_id] += line.total_kg
            rec.picking_id = self.env["stock.picking"]._athera_plantation_transfer(
                rec.company_id, per_block, incoming=True, origin=rec.name, date=rec.date
            )
            rec._make_wages()
            rec.sudo().state = "done"
        return True

    def _make_wages(self):
        self.ensure_one()
        Rate = self.env["athera.plantation.rate"]
        grouped = defaultdict(lambda: defaultdict(float))
        for line in self.line_ids:
            rate = Rate.search(
                [
                    ("company_id", "=", self.company_id.id),
                    ("crop_id", "=", line.block_id.crop_id.id),
                    ("work_type", "=", "harvest"),
                ],
                limit=1,
            )
            if not rate:
                continue
            key = (line.employee_id, rate)
            qty = line.bunches if rate.unit == "bunch" else line.total_kg
            grouped[key]["qty"] += qty
            grouped[key]["unripe"] += line.unripe
            grouped[key]["stalk"] += line.long_stalk
        vals = []
        for (employee, rate), values in grouped.items():
            wage, premium, penalty = rate._pay(values["qty"], values["unripe"], values["stalk"])
            vals.append(
                {
                    "company_id": self.company_id.id,
                    "date": self.date,
                    "employee_id": employee.id,
                    "sheet_id": self.id,
                    "rate_id": rate.id,
                    "quantity": values["qty"],
                    "basis": rate.basis,
                    "wage": wage,
                    "premium": premium,
                    "penalty": penalty,
                }
            )
        self.env["athera.plantation.wage"].sudo().create(vals)

    def action_cancel(self):
        self._check_manager()
        for rec in self.filtered(lambda r: r.state == "done"):
            rec._check_payroll_open()
            per_block = defaultdict(float)
            for line in rec.line_ids:
                per_block[line.block_id] += line.total_kg
            rec.return_picking_id = self.env["stock.picking"]._athera_plantation_transfer(
                rec.company_id, per_block, incoming=False, origin=rec.name, date=fields.Date.context_today(rec)
            )
            rec.wage_ids.sudo().unlink()
            rec.sudo().state = "cancel"
        self.filtered(lambda r: r.state == "draft").sudo().state = "cancel"
        return True

    def _check_payroll_open(self):
        """Hook for the payroll glue: refuse when the pay was already on a confirmed payslip."""
        return True

    def action_draft(self):
        self.filtered(lambda r: r.state == "cancel").sudo().write(
            {"state": "draft", "picking_id": False, "return_picking_id": False}
        )
        return True

    def unlink(self):
        if any(rec.state == "done" for rec in self):
            raise UserError(self.env._("Cancel a confirmed harvest sheet instead of deleting it."))
        return super().unlink()


class AtheraPlantationHarvestLine(models.Model):
    _name = "athera.plantation.harvest.line"
    _description = "Harvest Line"
    _order = "sheet_id, id"
    _check_company_auto = True

    sheet_id = fields.Many2one("athera.plantation.harvest", required=True, ondelete="cascade", index=True)
    company_id = fields.Many2one(related="sheet_id.company_id", store=True, index=True)
    date = fields.Date(related="sheet_id.date", store=True, index=True)
    mandor_id = fields.Many2one(related="sheet_id.mandor_id", store=True)
    state = fields.Selection(related="sheet_id.state", store=True)
    employee_id = fields.Many2one("hr.employee", string="Worker", required=True, check_company=True, index=True)
    block_id = fields.Many2one(
        "athera.plantation.block", required=True, check_company=True, index=True, domain=[("state", "=", "tm")]
    )
    afdeling_id = fields.Many2one(related="block_id.afdeling_id", store=True)
    crop_id = fields.Many2one(related="block_id.crop_id", store=True)
    bunches = fields.Integer(string="Bunches")
    kg = fields.Float(
        digits=(16, 0), compute="_compute_kg", store=True, readonly=False, help="Empty: bunches × average bunch weight."
    )
    loose_kg = fields.Float(string="Loose Fruit (kg)", digits=(16, 0), help="Brondolan.")
    total_kg = fields.Float(string="Total kg", compute="_compute_total", store=True, digits=(16, 0))
    kg_per_ha = fields.Float(string="kg per ha", compute="_compute_total", store=True, digits=(16, 1), aggregator="sum")
    unripe = fields.Integer(string="Unripe Bunches")
    long_stalk = fields.Integer(string="Long Stalks")

    @api.depends("bunches", "block_id.bunch_weight")
    def _compute_kg(self):
        for rec in self:
            if rec.bunches and rec.block_id.bunch_weight:
                rec.kg = round(rec.bunches * rec.block_id.bunch_weight)
            elif not rec.kg:
                rec.kg = 0.0

    @api.depends("kg", "loose_kg", "block_id.area")
    def _compute_total(self):
        for rec in self:
            rec.total_kg = rec.kg + rec.loose_kg
            rec.kg_per_ha = rec.total_kg / rec.block_id.area if rec.block_id.area else 0.0

    @api.constrains("bunches", "kg", "loose_kg", "unripe", "long_stalk")
    def _check_positive(self):
        for rec in self:
            if min(rec.bunches, rec.kg, rec.loose_kg, rec.unripe, rec.long_stalk) < 0:
                raise ValidationError(self.env._("Harvest figures cannot be negative."))

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        if any(line.sheet_id.state != "draft" for line in lines):
            raise UserError(self.env._("A confirmed harvest sheet cannot be changed."))
        return lines

    def write(self, vals):
        if any(line.sheet_id.state != "draft" for line in self):
            raise UserError(self.env._("A confirmed harvest sheet cannot be changed."))
        return super().write(vals)
