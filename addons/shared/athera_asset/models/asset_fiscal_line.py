from odoo import api, fields, models

from .depreciation import FISCAL_GROUPS, METHODS


class AtheraAssetFiscalLine(models.Model):
    """Fiscal depreciation per tax year (PMK 72/2023), next to the commercial depreciation of that year."""

    _name = "athera.asset.fiscal.line"
    _description = "Fiscal Depreciation"
    _order = "fiscal_year, asset_id"

    asset_id = fields.Many2one("athera.asset", required=True, ondelete="cascade", index=True)
    company_id = fields.Many2one(related="asset_id.company_id", store=True)
    currency_id = fields.Many2one(related="asset_id.currency_id")
    category_id = fields.Many2one(related="asset_id.category_id", store=True)
    fiscal_group = fields.Selection(FISCAL_GROUPS, related="asset_id.fiscal_group", store=True)
    fiscal_method = fields.Selection(METHODS, related="asset_id.fiscal_method", store=True, string="Method")
    acquisition_date = fields.Date(related="asset_id.acquisition_date", store=True)
    fiscal_cost = fields.Monetary(related="asset_id.fiscal_value", string="Fiscal Cost")
    fiscal_year = fields.Integer(required=True, aggregator=False)
    opening_value = fields.Monetary(string="Opening Fiscal Book Value")
    added_value = fields.Monetary(string="Capitalised")
    amount = fields.Monetary(string="Fiscal Depreciation")
    closing_value = fields.Monetary(string="Closing Fiscal Book Value")
    commercial_amount = fields.Monetary(string="Commercial Depreciation")
    fiscal_disposal_value = fields.Monetary(string="Fiscal Book Value at Disposal")
    commercial_disposal_value = fields.Monetary(string="Commercial Book Value at Disposal")
    correction = fields.Monetary(
        string="Fiscal Correction",
        compute="_compute_correction",
        store=True,
        help="Positive: add back to the commercial profit (commercial depreciation above fiscal; on disposal the "
        "fiscal loss is smaller).",
    )

    @api.depends("amount", "commercial_amount", "fiscal_disposal_value", "commercial_disposal_value")
    def _compute_correction(self):
        for line in self:
            line.correction = (
                line.commercial_amount - line.amount + line.commercial_disposal_value - line.fiscal_disposal_value
            )
