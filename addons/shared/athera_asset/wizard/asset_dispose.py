from odoo import api, fields, models
from odoo.exceptions import UserError

from ..models.depreciation import month_index


class AtheraAssetDispose(models.TransientModel):
    _name = "athera.asset.dispose"
    _description = "Dispose of or Sell an Asset"

    asset_id = fields.Many2one("athera.asset", required=True, readonly=True)
    company_id = fields.Many2one(related="asset_id.company_id")
    currency_id = fields.Many2one(related="asset_id.currency_id")
    date = fields.Date(required=True, default=fields.Date.context_today)
    mode = fields.Selection([("sale", "Sale"), ("scrap", "Scrap")], required=True, default="sale")
    partner_id = fields.Many2one("res.partner", string="Customer")
    price = fields.Monetary(string="Sale Price")
    create_invoice = fields.Boolean(string="Create Draft Customer Invoice", default=True)
    book_value = fields.Monetary(related="asset_id.book_value", string="Current Book Value")

    @api.onchange("mode")
    def _onchange_mode(self):
        if self.mode == "scrap":
            self.price = 0.0
            self.create_invoice = False

    def action_dispose(self):
        self.ensure_one()
        asset = self.asset_id
        asset._check_group()
        if asset.state not in ("running", "closed"):
            raise UserError(self.env._("Only running or fully depreciated assets can be disposed."))
        if self.date > fields.Date.context_today(self):
            raise UserError(self.env._("The disposal date cannot be in the future."))
        if self.date < asset.depreciation_start:
            raise UserError(self.env._("The disposal date is before the start of depreciation."))
        if month_index(self.date) <= max(
            [month_index(d) for d in asset.line_ids.filtered("move_id").mapped("date")] or [0]
        ):
            raise UserError(self.env._("Depreciation of that month is already posted; pick a later date."))
        if self.mode == "sale" and self.create_invoice and not self.partner_id:
            raise UserError(self.env._("Choose the customer for the sale invoice."))
        asset._post_before(month_index(self.date))
        category = asset.category_id
        label = self.env._("Disposal of %s", asset.display_name)
        asset.disposal_move_id = asset._create_move(
            self.date,
            label,
            [
                (category.account_depreciation_id, asset.depreciated_amount, label),
                (category.account_disposal_id, asset.book_value, label),
                (category.account_asset_id, -asset.value, label),
            ],
        )
        asset.sudo().write({"disposal_date": self.date, "state": "disposed"})
        asset._rebuild_fiscal()
        asset.message_post(body=self.env._("Disposed on %(date)s (%(mode)s).", date=self.date, mode=self.mode))
        if self.mode == "sale" and self.create_invoice:
            invoice = (
                self.env["account.move"]
                .sudo()
                .create(
                    {
                        "move_type": "out_invoice",
                        "partner_id": self.partner_id.id,
                        "invoice_date": self.date,
                        "company_id": asset.company_id.id,
                        "invoice_line_ids": [
                            (
                                0,
                                0,
                                {
                                    "name": self.env._("Sale of asset %s", asset.display_name),
                                    "account_id": category.account_disposal_id.id,
                                    "quantity": 1,
                                    "price_unit": self.price,
                                    "tax_ids": [(6, 0, [])],
                                },
                            )
                        ],
                    }
                )
            )
            asset.sale_invoice_id = invoice
            return {
                "type": "ir.actions.act_window",
                "res_model": "account.move",
                "view_mode": "form",
                "res_id": invoice.id,
            }
        return {"type": "ir.actions.act_window_close"}
