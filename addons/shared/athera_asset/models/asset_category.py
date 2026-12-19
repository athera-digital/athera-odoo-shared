from odoo import api, fields, models
from odoo.exceptions import ValidationError

from .depreciation import BUILDINGS, FISCAL_GROUPS, FISCAL_MONTHS, METHODS


class AtheraAssetCategory(models.Model):
    _name = "athera.asset.category"
    _description = "Asset Category"
    _order = "sequence, name"
    _check_company_auto = True

    name = fields.Char(required=True, translate=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one("res.company", required=True, default=lambda self: self.env.company)
    fiscal_group = fields.Selection(FISCAL_GROUPS, required=True, default="g1")
    method = fields.Selection(METHODS, string="Method", required=True, default="linear")
    months = fields.Integer(string="Useful Life (months)", required=True, default=48)
    account_asset_id = fields.Many2one(
        "account.account", string="Asset Account", check_company=True, domain=[("account_type", "=", "asset_fixed")]
    )
    account_depreciation_id = fields.Many2one(
        "account.account", string="Accumulated Depreciation Account", check_company=True
    )
    account_expense_id = fields.Many2one("account.account", string="Depreciation Expense Account", check_company=True)
    account_disposal_id = fields.Many2one(
        "account.account",
        string="Disposal Gain/Loss Account",
        check_company=True,
        help="Takes the book value when an asset is disposed and the price when it is sold.",
    )
    journal_id = fields.Many2one(
        "account.journal", string="Journal", check_company=True, domain=[("type", "=", "general")]
    )
    create_from_bill = fields.Selection(
        [("no", "No"), ("draft", "Draft Asset"), ("running", "Confirmed Asset")],
        string="Create from Bill",
        required=True,
        default="no",
        help="A posted vendor bill line on the asset account creates an asset of this category.",
    )
    asset_ids = fields.One2many("athera.asset", "category_id", string="Assets")
    asset_count = fields.Integer(compute="_compute_asset_count", string="Asset Count")

    @api.onchange("fiscal_group")
    def _onchange_fiscal_group(self):
        if FISCAL_MONTHS.get(self.fiscal_group):
            self.months = FISCAL_MONTHS[self.fiscal_group]
        if self.fiscal_group in BUILDINGS:
            self.method = "linear"

    @api.constrains("months")
    def _check_months(self):
        for rec in self:
            if rec.months <= 0:
                raise ValidationError(self.env._("The useful life must be at least one month."))

    @api.constrains("create_from_bill", "account_asset_id", "company_id")
    def _check_bill_account(self):
        for rec in self.filtered(lambda c: c.create_from_bill != "no"):
            if not rec.account_asset_id:
                raise ValidationError(self.env._("Set the asset account to create assets from bills."))
            if self.search_count(
                [
                    ("id", "!=", rec.id),
                    ("company_id", "=", rec.company_id.id),
                    ("account_asset_id", "=", rec.account_asset_id.id),
                    ("create_from_bill", "!=", "no"),
                ]
            ):
                raise ValidationError(self.env._("Only one category per asset account can create assets from bills."))

    def _compute_asset_count(self):
        counts = dict(
            self.env["athera.asset"]._read_group([("category_id", "in", self.ids)], ["category_id"], ["__count"])
        )
        for rec in self:
            rec.asset_count = counts.get(rec, 0)

    def missing_accounts(self):
        self.ensure_one()
        labels = {
            "account_asset_id": self.env._("Asset Account"),
            "account_depreciation_id": self.env._("Accumulated Depreciation Account"),
            "account_expense_id": self.env._("Depreciation Expense Account"),
            "account_disposal_id": self.env._("Disposal Gain/Loss Account"),
            "journal_id": self.env._("Journal"),
        }
        return [label for name, label in labels.items() if not self[name]]

    @api.model
    def action_create_fiscal_categories(self):
        """Create one category per Indonesian fiscal group for the current company (accounts left to fill)."""
        company = self.env.company
        existing = set(
            self.with_context(active_test=False).search([("company_id", "=", company.id)]).mapped("fiscal_group")
        )
        names = dict(self.env["athera.asset.category"]._fields["fiscal_group"]._description_selection(self.env))
        values = [
            {
                "name": names[group],
                "sequence": seq,
                "company_id": company.id,
                "fiscal_group": group,
                "months": FISCAL_MONTHS[group],
                "method": "linear",
            }
            for seq, (group, _label) in enumerate(FISCAL_GROUPS, start=1)
            if group != "none" and group not in existing
        ]
        self.create(values)
        return {
            "type": "ir.actions.client",
            "tag": "reload",
        }

    def action_open_assets(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id("athera_asset.action_asset")
        action["domain"] = [("category_id", "=", self.id)]
        action["context"] = {"default_category_id": self.id}
        return action
