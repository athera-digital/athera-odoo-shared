from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

STATES = [
    ("draft", "Draft"),
    ("open", "Approved"),
    ("done", "Closed"),
    ("revised", "Revised"),
    ("cancelled", "Cancelled"),
]


class AtheraBudget(models.Model):
    _name = "athera.budget"
    _description = "Budget"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "date_from desc, id desc"
    _check_company_auto = True

    name = fields.Char(required=True, tracking=True)
    company_id = fields.Many2one("res.company", required=True, default=lambda self: self.env.company, readonly=True)
    currency_id = fields.Many2one(related="company_id.currency_id")
    date_from = fields.Date(string="Start Date", required=True, default=lambda self: self._default_dates()["date_from"])
    date_to = fields.Date(string="End Date", required=True, default=lambda self: self._default_dates()["date_to"])
    user_id = fields.Many2one("res.users", string="Responsible", default=lambda self: self.env.user, tracking=True)
    note = fields.Text(string="Notes")
    state = fields.Selection(STATES, default="draft", required=True, readonly=True, copy=False, tracking=True)
    line_ids = fields.One2many("athera.budget.line", "budget_id", string="Budget Lines", copy=True)
    origin_id = fields.Many2one("athera.budget", string="Revision Of", readonly=True, copy=False, index=True)
    revision_ids = fields.One2many("athera.budget", "origin_id", string="Revisions")
    revision_count = fields.Integer(compute="_compute_counts")
    line_count = fields.Integer(compute="_compute_counts")
    planned_amount = fields.Monetary(string="Planned", compute="_compute_amounts", store=True)
    actual_amount = fields.Monetary(string="Actual", compute="_compute_amounts", store=True)
    achievement = fields.Float(string="Achievement (%)", compute="_compute_amounts", store=True, aggregator=None)
    overspent_count = fields.Integer(string="Overspent Lines", compute="_compute_amounts", store=True)

    _date_check = models.Constraint("CHECK(date_from <= date_to)", "The start date must be before the end date.")

    def _default_dates(self):
        return self.env.company.compute_fiscalyear_dates(fields.Date.context_today(self))

    @api.depends("line_ids", "revision_ids", "origin_id")
    def _compute_counts(self):
        for rec in self:
            rec.line_count = len(rec.line_ids)
            rec.revision_count = len(rec.revision_ids | rec.origin_id)

    @api.depends("line_ids.planned_amount", "line_ids.actual_amount", "line_ids.overspent")
    def _compute_amounts(self):
        for rec in self:
            rec.planned_amount = sum(rec.line_ids.mapped("planned_amount"))
            rec.actual_amount = sum(rec.line_ids.mapped("actual_amount"))
            rec.achievement = rec.planned_amount and 100.0 * rec.actual_amount / rec.planned_amount
            rec.overspent_count = len(rec.line_ids.filtered("overspent"))

    @api.constrains("date_from", "date_to")
    def _check_lines_in_period(self):
        self.line_ids._check_period()

    @api.ondelete(at_uninstall=False)
    def _unlink_only_draft(self):
        if self.filtered(lambda r: r.state not in ("draft", "cancelled")):
            raise UserError(self.env._("Only draft or cancelled budgets can be deleted."))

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

    def _check_group(self, group="athera_budget.group_manager"):
        if not self.env.su and not self.env.user.has_group(group):
            raise UserError(self.env._("Only a budget manager can do this."))

    def _check_state(self, *states):
        if self.filtered(lambda r: r.state not in states):
            raise UserError(self.env._("This action is not possible in the budget's current state."))

    # Workflow
    def action_approve(self):
        self._check_group()
        self._check_state("draft")
        if self.filtered(lambda r: not r.line_ids):
            raise UserError(self.env._("Add at least one budget line before approving."))
        self.sudo().state = "open"
        self._refresh_actual()

    def action_done(self):
        self._check_group()
        self._check_state("open")
        self._refresh_actual()
        self.sudo().state = "done"

    def action_cancel(self):
        self._check_group()
        self._check_state("draft", "open")
        self.sudo().state = "cancelled"

    def action_draft(self):
        self._check_group()
        self._check_state("open", "cancelled")
        self.sudo().state = "draft"

    def action_revise(self):
        self._check_group()
        self._check_state("open")
        self.ensure_one()
        root, depth = self, 0
        while root.origin_id:
            root, depth = root.origin_id, depth + 1
        revision = self.copy(
            {"name": self.env._("%(name)s Rev %(number)s", name=root.name, number=depth + 1), "origin_id": self.id}
        )
        self.sudo().state = "revised"
        return {
            "type": "ir.actions.act_window",
            "res_model": self._name,
            "res_id": revision.id,
            "view_mode": "form",
        }

    def action_refresh_actual(self):
        self._refresh_actual()
        return True

    # Actuals
    def _refresh_actual(self):
        self.line_ids._refresh_actual()

    @api.model
    def _cron_refresh_actual(self):
        self.search([("state", "=", "open")])._refresh_actual()

    @api.model
    def _refresh_open(self):
        """Refresh the approved budgets of the allowed companies (menu actions)."""
        self.sudo().search([("state", "=", "open"), ("company_id", "in", self.env.companies.ids)])._refresh_actual()

    @api.model
    def action_open_budgets(self):
        self._refresh_open()
        action = self.env["ir.actions.act_window"]._for_xml_id("athera_budget.action_budget_window")
        return action

    # Smart buttons
    def action_open_lines(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Budget Analysis"),
            "res_model": "athera.budget.line",
            "view_mode": "pivot,graph,list",
            "domain": [("budget_id", "=", self.id)],
            "context": {"default_budget_id": self.id},
        }

    def action_open_revisions(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Revisions"),
            "res_model": self._name,
            "view_mode": "list,form",
            "domain": [("id", "in", (self.revision_ids | self.origin_id).ids)],
        }

    def action_generate(self):
        self.ensure_one()
        self._check_state("draft")
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Fill Monthly Lines"),
            "res_model": "athera.budget.generate",
            "view_mode": "form",
            "target": "new",
            "context": {"default_budget_id": self.id},
        }
