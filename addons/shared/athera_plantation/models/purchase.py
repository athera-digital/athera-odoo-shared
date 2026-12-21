from dateutil.relativedelta import relativedelta

from odoo import Command, fields, models
from odoo.exceptions import UserError


class PurchaseOrder(models.Model):
    _inherit = "purchase.order"

    athera_price_id = fields.Many2one(
        "athera.plantation.price", string="Crop Price Period", readonly=True, copy=False, index="btree_not_null"
    )
    athera_ticket_ids = fields.One2many("athera.plantation.ticket", "purchase_id", string="Weighbridge Tickets")
    athera_ticket_count = fields.Integer(compute="_compute_athera_ticket_count")

    def _compute_athera_ticket_count(self):
        for rec in self:
            rec.athera_ticket_count = len(rec.athera_ticket_ids)

    def action_athera_open_tickets(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Weighbridge Tickets"),
            "res_model": "athera.plantation.ticket",
            "view_mode": "list,form",
            "domain": [("purchase_id", "=", self.id)],
        }

    def action_athera_farmer_bill(self, open_bill=True):
        """Vendor bill of the received crop, with farmer advances deducted and PPh 22 when the company collects it."""
        bills = self.env["account.move"]
        for order in self:
            if not order.athera_price_id:
                raise UserError(self.env._("%s is not a farmer purchase.", order.name))
            before = order.invoice_ids
            order.action_create_invoice()
            bill = order.invoice_ids - before
            if not bill:
                continue
            bill._athera_farmer_deductions()
            bills |= bill
        if open_bill and len(bills) == 1:
            return {
                "type": "ir.actions.act_window",
                "res_model": "account.move",
                "res_id": bills.id,
                "view_mode": "form",
            }
        return bills


class AccountMove(models.Model):
    _inherit = "account.move"

    def _athera_crop_amount(self):
        self.ensure_one()
        return sum(self.invoice_line_ids.filtered("purchase_line_id.order_id.athera_price_id").mapped("price_subtotal"))

    def _athera_farmer_deductions(self):
        self.ensure_one()
        company = self.company_id
        crop_amount = self._athera_crop_amount()
        lines = []
        if company.athera_plt_pph22_collector:
            if not company.athera_plt_pph22_account_id:
                raise UserError(self.env._("Set the PPh 22 payable account in the Plantation settings."))
            month = (self.invoice_date or fields.Date.context_today(self)).replace(day=1)
            others = self.search(
                [
                    ("id", "!=", self.id),
                    ("company_id", "=", company.id),
                    ("move_type", "=", "in_invoice"),
                    ("state", "!=", "cancel"),
                    ("commercial_partner_id", "=", self.commercial_partner_id.id),
                    ("invoice_date", ">=", month),
                    ("invoice_date", "<", month + relativedelta(months=1)),
                ]
            )
            monthly = crop_amount + sum(bill._athera_crop_amount() for bill in others)
            if monthly > company.athera_plt_pph22_threshold:
                lines.append(
                    {
                        "name": self.env._("PPh 22 %(rate)s %%", rate=company.athera_plt_pph22_rate),
                        "account_id": company.athera_plt_pph22_account_id.id,
                        "quantity": 1,
                        "price_unit": -company.currency_id.round(crop_amount * company.athera_plt_pph22_rate / 100.0),
                        "tax_ids": [Command.clear()],
                        "athera_plt_pph22": True,
                    }
                )
        remaining = crop_amount + sum(line["price_unit"] for line in lines)
        advances = self.env["athera.plantation.advance"].search(
            [
                ("company_id", "=", company.id),
                ("partner_id", "=", self.commercial_partner_id.id),
                ("state", "=", "posted"),
                ("balance", ">", 0),
            ],
            order="date, id",
        )
        for advance in advances:
            amount = min(advance.balance, remaining)
            if amount <= 0:
                break
            remaining -= amount
            lines.append(
                {
                    "name": self.env._("Advance deduction %s", advance.name),
                    "account_id": advance.account_id.id,
                    "quantity": 1,
                    "price_unit": -amount,
                    "tax_ids": [Command.clear()],
                    "athera_advance_id": advance.id,
                }
            )
        if lines:
            self.write({"invoice_line_ids": [Command.create(vals) for vals in lines]})


class AccountMoveLine(models.Model):
    _inherit = "account.move.line"

    athera_advance_id = fields.Many2one("athera.plantation.advance", index="btree_not_null", copy=False)
    athera_plt_pph22 = fields.Boolean(copy=False)
