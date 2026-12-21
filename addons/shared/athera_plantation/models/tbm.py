from datetime import timedelta

from odoo import Command, api, fields, models
from odoo.exceptions import UserError


class AtheraPlantationCapitalisation(models.Model):
    """Cost of an immature (TBM) block for a period moved from expense to the TBM account."""

    _name = "athera.plantation.capitalisation"
    _description = "TBM Capitalisation"
    _order = "date_to desc, id desc"

    block_id = fields.Many2one("athera.plantation.block", required=True, ondelete="restrict", index=True)
    company_id = fields.Many2one(related="block_id.company_id", store=True)
    currency_id = fields.Many2one(related="company_id.currency_id")
    date_from = fields.Date(required=True)
    date_to = fields.Date(required=True)
    amount = fields.Monetary(required=True, help="Positive: capitalised; negative: transferred to the asset.")
    move_id = fields.Many2one("account.move", string="Journal Entry", required=True, ondelete="restrict")


class AtheraPlantationBlock(models.Model):
    _inherit = "athera.plantation.block"

    capitalisation_ids = fields.One2many("athera.plantation.capitalisation", "block_id")

    def _tbm_accounts(self):
        company = self.company_id
        if not company.athera_plt_tbm_account_id or not company.athera_plt_tbm_contra_account_id:
            raise UserError(self.env._("Set the TBM accounts in the Plantation settings."))
        return company.athera_plt_tbm_account_id, company.athera_plt_tbm_contra_account_id

    def _tbm_journal(self):
        journal = self.env["account.journal"].search(
            [("company_id", "=", self.company_id.id), ("type", "=", "general")], limit=1
        )
        if not journal:
            raise UserError(self.env._("Company %s has no miscellaneous journal.", self.company_id.name))
        return journal

    def action_capitalise(self, date_to=None):
        """Capitalise the block cost since the last capitalisation up to date_to (default: today). Once per period."""
        date_to = date_to or fields.Date.context_today(self)
        for rec in self:
            if rec.state != "tbm":
                raise UserError(self.env._("Only immature (TBM) blocks are capitalised."))
            date_from = (rec.tbm_capitalised_to + timedelta(days=1)) if rec.tbm_capitalised_to else None
            if date_from and date_from > date_to:
                raise UserError(
                    self.env._(
                        "Block %(block)s is capitalised up to %(date)s.", block=rec.code, date=rec.tbm_capitalised_to
                    )
                )
            amount = rec.company_id.currency_id.round(
                rec._cost(date_from or fields.Date.to_date("1900-01-01"), date_to).get(rec.id, 0.0)
            )
            if amount <= 0:
                rec.tbm_capitalised_to = date_to
                continue
            tbm, contra = rec._tbm_accounts()
            label = self.env._("TBM capitalisation %(block)s up to %(date)s", block=rec.code, date=date_to)
            move = rec._tbm_move(date_to, label, [(tbm, amount), (contra, -amount)])
            self.env["athera.plantation.capitalisation"].create(
                {
                    "block_id": rec.id,
                    "date_from": date_from or date_to,
                    "date_to": date_to,
                    "amount": amount,
                    "move_id": move.id,
                }
            )
            rec.tbm_capitalised_to = date_to
        return True

    def _tbm_move(self, date, label, lines):
        move = self.env["account.move"].create(
            {
                "move_type": "entry",
                "journal_id": self._tbm_journal().id,
                "date": date,
                "ref": label,
                "line_ids": [
                    Command.create(
                        {
                            "name": label,
                            "account_id": account.id,
                            "debit": max(amount, 0.0),
                            "credit": max(-amount, 0.0),
                        }
                    )
                    for account, amount in lines
                ],
            }
        )
        move.action_post()
        return move

    def action_make_mature(self, date=None, category=None):
        """TBM → TM: move the TBM balance to a running plantation asset (PSAK 216; fiscal Kelompok 4)."""
        self.ensure_one()
        date = date or fields.Date.context_today(self)
        if self.state != "tbm":
            raise UserError(self.env._("Block %s is not immature (TBM).", self.code))
        category = category or self.env["athera.asset.category"].search(
            [("company_id", "=", self.company_id.id), ("athera_plantation", "=", True)], limit=1
        )
        if not category:
            raise UserError(self.env._("Create an asset category for bearer plants (marked Plantation) first."))
        if not self.tbm_capitalised_to or self.tbm_capitalised_to < date:
            self.action_capitalise(date)
        balance = self.tbm_balance
        asset = self.env["athera.asset"]
        if balance > 0:
            tbm, _contra = self._tbm_accounts()
            if not category.account_asset_id:
                raise UserError(self.env._("Category %s has no asset account.", category.display_name))
            label = self.env._("Block %(block)s mature (TM) %(date)s", block=self.code, date=date)
            move = self._tbm_move(date, label, [(category.account_asset_id, balance), (tbm, -balance)])
            self.env["athera.plantation.capitalisation"].create(
                {"block_id": self.id, "date_from": date, "date_to": date, "amount": -balance, "move_id": move.id}
            )
            asset = asset.create(
                {
                    "name": self.env._("Plantation block %s", self.code),
                    "category_id": category.id,
                    "company_id": self.company_id.id,
                    "acquisition_date": date,
                    "original_value": balance,
                    "months": (self.crop_id.life_years or 25) * 12,
                    "fiscal_group": "g4",
                }
            )
            asset.action_confirm()
        self.write({"state": "tm", "mature_date": date, "asset_id": asset.id})
        return True


class AtheraAssetCategory(models.Model):
    _inherit = "athera.asset.category"

    athera_plantation = fields.Boolean(string="Bearer Plants", help="Used when a plantation block becomes mature.")


class AtheraPlantationBlockMature(models.TransientModel):
    _name = "athera.plantation.mature.wizard"
    _description = "Make Block Mature"

    block_id = fields.Many2one("athera.plantation.block", required=True)
    date = fields.Date(required=True, default=fields.Date.context_today)
    category_id = fields.Many2one("athera.asset.category", required=True, domain="[('athera_plantation', '=', True)]")

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        category = self.env["athera.asset.category"].search([("athera_plantation", "=", True)], limit=1)
        if category:
            res.setdefault("category_id", category.id)
        return res

    def action_apply(self):
        self.block_id.action_make_mature(self.date, self.category_id)
        return {"type": "ir.actions.act_window_close"}
