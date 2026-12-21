from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError

COUNT_UNITS = [("bunch", "Bunches (janjang)"), ("none", "None")]
BLOCK_STATES = [("tbm", "Immature (TBM)"), ("tm", "Mature (TM)"), ("replant", "Replanting"), ("inactive", "Inactive")]


class AtheraPlantationCrop(models.Model):
    _name = "athera.plantation.crop"
    _description = "Plantation Crop"
    _order = "sequence, name"

    name = fields.Char(required=True, translate=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one("res.company", help="Empty: shared by every company.")
    product_id = fields.Many2one(
        "product.product",
        string="Crop Product",
        domain=[("is_storable", "=", True)],
        help="Storable product in kg received by the harvest sheets and the weighbridge.",
    )
    count_unit = fields.Selection(COUNT_UNITS, required=True, default="none")
    maturity_years = fields.Integer(string="Years to Maturity", default=3)
    life_years = fields.Integer(string="Useful Life (years)", default=25, help="Commercial useful life once mature.")


class AtheraPlantationAfdeling(models.Model):
    _name = "athera.plantation.afdeling"
    _description = "Afdeling"
    _order = "code"
    _rec_names_search = ["code", "name"]

    code = fields.Char(required=True)
    name = fields.Char(required=True)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one("res.company", required=True, default=lambda self: self.env.company)
    manager_id = fields.Many2one("hr.employee", string="Assistant", check_company=True)
    block_ids = fields.One2many("athera.plantation.block", "afdeling_id", string="Blocks")
    block_count = fields.Integer(compute="_compute_totals")
    area = fields.Float(string="Area (ha)", digits=(16, 2), compute="_compute_totals")

    _code_unique = models.Constraint("UNIQUE(company_id, code)", "Afdeling code must be unique per company.")

    @api.depends("block_ids.area")
    def _compute_totals(self):
        for rec in self:
            rec.block_count = len(rec.block_ids)
            rec.area = sum(rec.block_ids.mapped("area"))

    @api.depends("code", "name")
    def _compute_display_name(self):
        for rec in self:
            rec.display_name = f"{rec.code} {rec.name}" if rec.code else rec.name

    def action_open_blocks(self):
        return self.block_ids._athera_action(self.env._("Blocks"), "list,kanban,form")


class AtheraPlantationBlock(models.Model):
    _name = "athera.plantation.block"
    _description = "Plantation Block"
    _inherit = ["mail.thread"]
    _order = "afdeling_id, code"
    _rec_name = "code"
    _check_company_auto = True

    code = fields.Char(required=True, tracking=True)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one("res.company", required=True, default=lambda self: self.env.company)
    currency_id = fields.Many2one(related="company_id.currency_id")
    afdeling_id = fields.Many2one("athera.plantation.afdeling", required=True, check_company=True, index=True)
    crop_id = fields.Many2one("athera.plantation.crop", required=True, tracking=True)
    count_unit = fields.Selection(related="crop_id.count_unit")
    area = fields.Float(string="Area (ha)", digits=(16, 2), required=True)
    planting_year = fields.Integer()
    tree_count = fields.Integer(string="Trees")
    density = fields.Float(string="Trees per ha", digits=(16, 1), compute="_compute_density")
    state = fields.Selection(BLOCK_STATES, string="Status", required=True, default="tbm", tracking=True)
    bunch_weight = fields.Float(
        string="Average Bunch Weight (kg)",
        digits=(16, 2),
        help="BJR: kg per bunch, used when a harvest line has no kg.",
    )
    analytic_account_id = fields.Many2one("account.analytic.account", readonly=True, copy=False, ondelete="restrict")
    asset_id = fields.Many2one("athera.asset", string="Mature Plantation Asset", readonly=True, copy=False)
    mature_date = fields.Date(readonly=True, copy=False)
    harvest_line_ids = fields.One2many("athera.plantation.harvest.line", "block_id")
    work_ids = fields.One2many("athera.plantation.work", "block_id")
    tbm_capitalised_to = fields.Date(string="TBM Capitalised Up To", readonly=True, copy=False)
    tbm_balance = fields.Monetary(string="TBM Balance", compute="_compute_tbm_balance")
    kg_month = fields.Float(string="Harvest This Month (kg)", compute="_compute_figures", digits=(16, 0))
    kg_year = fields.Float(string="Harvest Last 12 Months (kg)", compute="_compute_figures", digits=(16, 0))
    ton_per_ha = fields.Float(string="Ton per ha (12 months)", compute="_compute_figures", digits=(16, 2))
    cost_month = fields.Monetary(string="Cost This Month", compute="_compute_figures")
    cost_per_kg = fields.Monetary(string="Cost per kg This Month", compute="_compute_figures")
    harvest_count = fields.Integer(compute="_compute_counts")
    work_count = fields.Integer(compute="_compute_counts")

    _code_unique = models.Constraint("UNIQUE(company_id, code)", "Block code must be unique per company.")
    _area_positive = models.Constraint("CHECK(area > 0)", "The area of a block must be positive.")

    @api.depends("tree_count", "area")
    def _compute_density(self):
        for rec in self:
            rec.density = rec.tree_count / rec.area if rec.area else 0.0

    def _compute_counts(self):
        for rec in self:
            rec.harvest_count = len(rec.harvest_line_ids)
            rec.work_count = len(rec.work_ids)

    @api.depends("asset_id", "capitalisation_ids.amount", "capitalisation_ids.move_id.state")
    def _compute_tbm_balance(self):
        Cap = self.env["athera.plantation.capitalisation"].sudo()
        for rec in self:
            caps = Cap.search([("block_id", "=", rec.id), ("move_id.state", "=", "posted")])
            rec.tbm_balance = 0.0 if rec.asset_id else sum(caps.mapped("amount"))

    def _harvest_kg(self, date_from, date_to):
        lines = (
            self.env["athera.plantation.harvest.line"]
            .sudo()
            ._read_group(
                [
                    ("block_id", "in", self.ids),
                    ("sheet_id.state", "=", "done"),
                    ("date", ">=", date_from),
                    ("date", "<=", date_to),
                ],
                ["block_id"],
                ["kg:sum"],
            )
        )
        return {block.id: kg for block, kg in lines}

    def _analytic_domain(self):
        self.ensure_one()
        return [(self.analytic_account_id.plan_id._column_name(), "=", self.analytic_account_id.id)]

    def _cost(self, date_from, date_to):
        """Cost per block from its analytic account (positive = cost), capitalisation entries left out."""
        result = {}
        Line = self.env["account.analytic.line"].sudo()
        for rec in self.filtered("analytic_account_id"):
            [[amount]] = Line._read_group(
                [
                    *rec._analytic_domain(),
                    ("date", ">=", date_from),
                    ("date", "<=", date_to),
                    ("amount", "<", 0),
                ],
                [],
                ["amount:sum"],
            )
            result[rec.id] = -(amount or 0.0)
        return result

    def _compute_figures(self):
        today = fields.Date.context_today(self)
        month_start = today.replace(day=1)
        year_start = today - timedelta(days=365)
        month = self._harvest_kg(month_start, today)
        year = self._harvest_kg(year_start, today)
        cost = self._cost(month_start, today)
        for rec in self:
            rec.kg_month = month.get(rec.id, 0.0)
            rec.kg_year = year.get(rec.id, 0.0)
            rec.ton_per_ha = rec.kg_year / 1000.0 / rec.area if rec.area else 0.0
            rec.cost_month = cost.get(rec.id, 0.0)
            rec.cost_per_kg = rec.cost_month / rec.kg_month if rec.kg_month else 0.0

    @api.model
    def _athera_plan(self):
        plan = self.env.ref("athera_plantation.analytic_plan_block", raise_if_not_found=False)
        if not plan:
            raise UserError(self.env._("The analytic plan for blocks is missing; update the Plantation module."))
        return plan

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        plan = self._athera_plan()
        for rec in records:
            rec.analytic_account_id = (
                self.env["account.analytic.account"]
                .sudo()
                .create({"name": rec.code, "plan_id": plan.id, "company_id": rec.company_id.id})
            )
        return records

    def write(self, vals):
        res = super().write(vals)
        if "code" in vals:
            for rec in self.filtered("analytic_account_id"):
                rec.analytic_account_id.sudo().name = rec.code
        if "active" in vals:
            self.analytic_account_id.sudo().active = vals["active"]
        return res

    @api.constrains("afdeling_id", "company_id")
    def _check_afdeling(self):
        for rec in self:
            if rec.afdeling_id.company_id != rec.company_id:
                raise ValidationError(self.env._("The afdeling belongs to another company."))

    def _athera_action(self, name, view_mode, res_model=None, domain=None, context=None):
        return {
            "type": "ir.actions.act_window",
            "name": name,
            "res_model": res_model or self._name,
            "view_mode": view_mode,
            "domain": domain if domain is not None else [("id", "in", self.ids)],
            "context": context or {},
        }

    def action_open_harvest(self):
        self.ensure_one()
        return self._athera_action(
            self.env._("Harvest"),
            "list,pivot,graph",
            "athera.plantation.harvest.line",
            [("block_id", "=", self.id)],
        )

    def action_open_work(self):
        self.ensure_one()
        return self._athera_action(
            self.env._("Field Work"),
            "list,form,calendar",
            "athera.plantation.work",
            [("block_id", "=", self.id)],
            {"default_block_id": self.id},
        )

    def action_open_costs(self):
        self.ensure_one()
        return self._athera_action(
            self.env._("Costs"),
            "list,pivot,graph",
            "account.analytic.line",
            self._analytic_domain(),
        )

    def action_open_asset(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "res_model": "athera.asset",
            "res_id": self.asset_id.id,
            "view_mode": "form",
        }
