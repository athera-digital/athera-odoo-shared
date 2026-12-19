from odoo import api, fields, models
from odoo.exceptions import UserError


class AccountMove(models.Model):
    _inherit = "account.move"

    athera_asset_id = fields.Many2one(
        "athera.asset", string="Asset", readonly=True, copy=False, index="btree_not_null", ondelete="restrict"
    )
    athera_bill_asset_ids = fields.One2many("athera.asset", "bill_move_id", string="Assets from this Bill")
    athera_bill_asset_count = fields.Integer(compute="_compute_athera_bill_asset_count", string="Asset Count")

    @api.depends("athera_bill_asset_ids")
    def _compute_athera_bill_asset_count(self):
        for move in self:
            move.athera_bill_asset_count = len(move.athera_bill_asset_ids)

    def _post(self, soft=True):
        posted = super()._post(soft=soft)
        posted.filtered(lambda m: m.move_type == "in_invoice")._athera_create_assets()
        return posted

    def _athera_create_assets(self):
        categories = (
            self.env["athera.asset.category"]
            .sudo()
            .search([("create_from_bill", "!=", "no"), ("company_id", "in", self.company_id.ids)])
        )
        by_account = {(c.company_id.id, c.account_asset_id.id): c for c in categories}
        if not by_account:
            return
        done = set(self.env["athera.asset"].sudo().search([("bill_line_id", "in", self.line_ids.ids)]).bill_line_id.ids)
        values, confirm = [], []
        for move in self:
            for line in move.invoice_line_ids.filtered(lambda line: line.display_type == "product"):
                category = by_account.get((move.company_id.id, line.account_id.id))
                if not category or line.id in done or move.currency_id.is_zero(line.balance) or line.balance < 0:
                    continue
                values.append(
                    {
                        "name": line.name or line.product_id.display_name or move.name,
                        "category_id": category.id,
                        "company_id": move.company_id.id,
                        "partner_id": move.partner_id.id,
                        "acquisition_date": move.invoice_date or move.date,
                        "original_value": line.balance,
                        "bill_move_id": move.id,
                        "bill_line_id": line.id,
                    }
                )
                confirm.append(category.create_from_bill == "running")
        assets = self.env["athera.asset"].sudo().create(values)
        assets.filtered(lambda a: confirm[assets.ids.index(a.id)]).action_confirm()

    def button_draft(self):
        assets = self.sudo().athera_bill_asset_ids
        blocked = assets.filtered(
            lambda a: a.state != "draft" and (a.state != "running" or a.line_ids.filtered("move_id") or a.change_ids)
        )
        if blocked:
            raise UserError(
                self.env._(
                    "These assets from the bill already have entries; dispose of or reverse them first: %s",
                    ", ".join(blocked.mapped("display_name")),
                )
            )
        assets.with_context(athera_asset_force_unlink=True).unlink()
        return super().button_draft()

    def action_open_athera_bill_assets(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id("athera_asset.action_asset")
        action["domain"] = [("bill_move_id", "=", self.id)]
        action["context"] = {"create": False}
        return action

    def action_open_athera_asset(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "res_model": "athera.asset",
            "view_mode": "form",
            "res_id": self.athera_asset_id.id,
        }
