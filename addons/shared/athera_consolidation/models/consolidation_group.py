from odoo import api, fields, models
from odoo.exceptions import ValidationError


class AtheraConsolidationGroup(models.Model):
    """A parent company and its wholly owned subsidiaries, reported as one."""

    _name = "athera.consolidation.group"
    _description = "Consolidation Group"
    _inherit = ["mail.thread"]
    _order = "name"

    name = fields.Char(required=True, tracking=True)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one(
        "res.company",
        string="Parent Company",
        required=True,
        default=lambda self: self.env.company,
        tracking=True,
        help="The group's parent. Always a member; its chart of accounts gives the account codes of the reports.",
    )
    currency_id = fields.Many2one(related="company_id.currency_id")
    member_ids = fields.One2many("athera.consolidation.member", "group_id", string="Members")
    member_company_ids = fields.Many2many(
        "res.company", string="Member Companies", compute="_compute_member_company_ids"
    )
    ownership = fields.Char(default="100 %", readonly=True, help="Only wholly owned subsidiaries are consolidated.")
    adjustment_ids = fields.One2many("athera.consolidation.adjustment", "group_id", string="Adjustments")
    adjustment_draft_count = fields.Integer(compute="_compute_adjustment_draft_count", string="Draft Adjustments")

    # Overview figures (this fiscal year of the parent, to today)
    revenue_year = fields.Monetary(string="Revenue This Year", compute="_compute_figures")
    net_profit_year = fields.Monetary(string="Net Profit This Year", compute="_compute_figures")
    total_assets = fields.Monetary(compute="_compute_figures")
    mismatch_total = fields.Monetary(string="Inter-company Differences", compute="_compute_figures")

    _name_unique = models.Constraint("UNIQUE(name, company_id)", "A group name is used once per parent company.")

    @api.depends("member_ids.company_id")
    def _compute_member_company_ids(self):
        for group in self:
            group.member_company_ids = group.member_ids.company_id

    @api.depends("adjustment_ids.state")
    def _compute_adjustment_draft_count(self):
        for group in self:
            group.adjustment_draft_count = len(group.adjustment_ids.filtered(lambda a: a.state == "draft"))

    def _compute_figures(self):
        report = self.env["athera.consolidation.report"]
        for group in self:
            group.revenue_year = group.net_profit_year = group.total_assets = group.mismatch_total = 0.0
            if not group.id or len(group.member_ids) < 2 or not report._can_read(group):
                continue
            figures = group._figures()
            group.revenue_year = figures["revenue_year"]
            group.net_profit_year = figures["net_profit_year"]
            group.total_assets = figures["total_assets"]
            group.mismatch_total = figures["mismatch_total"]

    def _figures(self):
        self.ensure_one()
        report = self.env["athera.consolidation.report"]
        today = fields.Date.context_today(self)
        start = self.company_id.compute_fiscalyear_dates(today)["date_from"]
        pl = report.profit_loss(self.id, start, today)
        bs = report.balance_sheet(self.id, today)
        ic = report.intercompany(self.id, start, today)
        return {
            "revenue_year": pl["totals"]["revenue"][-1],
            "net_profit_year": pl["totals"]["net_profit"][-1],
            "total_assets": bs["totals"]["total_assets"][-1],
            "mismatch_total": sum(abs(row["difference"]) for row in ic["rows"]),
        }

    def overview_figures(self):
        """Figures per group for Athera Insight: one dict per group."""
        return [
            {
                "group": group.name,
                "currency": group.currency_id.name,
                **group._figures(),
                "adjustment_draft_count": group.adjustment_draft_count,
            }
            for group in self
        ]

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            parent = vals.get("company_id") or self.env.company.id
            listed = [cmd[2].get("company_id") for cmd in vals.get("member_ids", []) if cmd[0] == 0]
            if parent not in listed:
                vals["member_ids"] = [(0, 0, {"company_id": parent}), *vals.get("member_ids", [])]
        return super().create(vals_list)

    @api.constrains("company_id", "member_ids")
    def _check_members(self):
        for group in self:
            companies = group.member_ids.company_id
            if group.company_id not in companies:
                raise ValidationError(self.env._("The parent company must be a member of %s.", group.name))
            if len(companies) != len(group.member_ids):
                raise ValidationError(self.env._("A company can be a member of %s only once.", group.name))
            wrong = companies - companies.filtered_domain([("currency_id", "=", group.currency_id.id)])
            if wrong:
                raise ValidationError(
                    self.env._(
                        "All members must use %(currency)s, like the parent: %(companies)s.",
                        currency=group.currency_id.name,
                        companies=", ".join(wrong.mapped("name")),
                    )
                )
            branches = companies.filtered("parent_id")
            if branches:
                raise ValidationError(
                    self.env._(
                        "Add the main company, not its branch: %s. Branches are included with their main company.",
                        ", ".join(branches.mapped("name")),
                    )
                )

    def action_open_report(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "athera_consolidation.action_athera_consolidation_report_wizard"
        )
        action["context"] = {"default_group_id": self.id}
        return action

    def action_open_adjustments(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "athera_consolidation.action_athera_consolidation_adjustment"
        )
        action["domain"] = [("group_id", "=", self.id)]
        action["context"] = {"default_group_id": self.id}
        return action

    def action_open_intercompany(self):
        self.ensure_one()
        action = self.action_open_report()
        action["context"] = {**action["context"], "default_report": "intercompany"}
        return action


class AtheraConsolidationMember(models.Model):
    _name = "athera.consolidation.member"
    _description = "Consolidation Group Member"
    _order = "is_parent desc, company_id"

    group_id = fields.Many2one("athera.consolidation.group", required=True, ondelete="cascade", index=True)
    company_id = fields.Many2one("res.company", required=True, ondelete="restrict")
    is_parent = fields.Boolean(compute="_compute_is_parent", store=True, string="Parent")
    parent_company_id = fields.Many2one(related="group_id.company_id", string="Group Parent")
    investment_account_id = fields.Many2one(
        "account.account",
        string="Investment Account (Parent)",
        help="Account in the parent's books holding the investment in this subsidiary. Its balance is eliminated "
        "against the subsidiary's paid-in capital (accounts of type Equity). When several subsidiaries share the "
        "account, only its items with the subsidiary as partner count.",
    )

    @api.depends("company_id", "group_id.company_id")
    def _compute_is_parent(self):
        for member in self:
            member.is_parent = member.company_id == member.group_id.company_id

    @api.constrains("company_id", "group_id")
    def _check_group_members(self):
        self.group_id._check_members()

    @api.constrains("investment_account_id", "company_id", "group_id")
    def _check_investment_account(self):
        for member in self:
            account = member.investment_account_id
            if not account:
                continue
            if member.is_parent:
                raise ValidationError(self.env._("The parent has no investment account to eliminate."))
            if member.group_id.company_id.root_id not in account.company_ids:
                raise ValidationError(self.env._("The investment account must belong to the parent company."))

    def _companies(self):
        """The member company and its branches."""
        return self.env["res.company"].sudo().search([("id", "child_of", self.company_id.ids)])
