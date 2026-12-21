from odoo import Command, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import format_datetime


class AtheraRentalSwapWizard(models.TransientModel):
    _name = "athera.rental.swap.wizard"
    _description = "Swap a Rented Unit"

    order_id = fields.Many2one("sale.order", required=True, readonly=True, ondelete="cascade")
    line_id = fields.Many2one(
        "sale.order.line",
        string="Line",
        required=True,
        domain="[('order_id', '=', order_id), ('athera_is_rental', '=', True), ('product_id.tracking', '=', 'serial')]",
        compute="_compute_line_id",
        store=True,
        readonly=False,
        precompute=True,
    )
    product_id = fields.Many2one(related="line_id.product_id")
    out_lot_ids = fields.Many2many("stock.lot", compute="_compute_out_lot_ids")
    old_lot_id = fields.Many2one("stock.lot", string="Unit Out", required=True, domain="[('id', 'in', out_lot_ids)]")
    new_lot_id = fields.Many2one(
        "stock.lot", string="Replacement Unit", required=True, domain="[('product_id', '=', product_id)]"
    )
    date = fields.Datetime(string="Date", required=True, default=fields.Datetime.now)
    reason = fields.Char(string="Reason", help="e.g. service, breakdown")

    @api.depends("order_id")
    def _compute_line_id(self):
        for wizard in self:
            lines = wizard.order_id.order_line.filtered(
                lambda line: line.athera_is_rental and line.product_id.tracking == "serial"
            )
            wizard.line_id = lines[:1]

    @api.depends("line_id")
    def _compute_out_lot_ids(self):
        for wizard in self:
            line = wizard.line_id
            wizard.out_lot_ids = line.athera_picked_lot_ids - line.athera_returned_lot_ids

    def action_swap(self):
        self.ensure_one()
        order, line = self.order_id, self.line_id
        old, new = self.old_lot_id, self.new_lot_id
        if old not in self.out_lot_ids:
            raise UserError(self.env._("%s is not out on this rental.", old.name))
        if new.product_id != line.product_id:
            raise UserError(self.env._("The replacement must be a unit of %s.", line.product_id.display_name))
        busy = line._athera_busy_lots()
        rented, damaged = order.company_id._athera_rental_locations()
        quants = (
            self.env["stock.quant"]
            .sudo()
            .search([("lot_id", "=", new.id), ("quantity", ">", 0), ("location_id.usage", "=", "internal")])
        )
        if new in busy or not quants.filtered(lambda q: q.location_id not in (rented | damaged)):
            raise UserError(self.env._("%s is not free for the rest of the contract.", new.name))
        back = order._athera_transfer("return", [(line, 1, old)])
        out = order._athera_transfer("pickup", [(line, 1, new)])
        line.write(
            {
                "athera_picked_lot_ids": [Command.unlink(old.id), Command.link(new.id)],
                "athera_lot_ids": [Command.unlink(old.id), Command.link(new.id)],
            }
        )
        order.message_post(
            body=self.env._(
                "Unit swapped on %(date)s: %(old)s → %(new)s (%(reason)s). Transfers: %(back)s, %(out)s",
                date=format_datetime(self.env, self.date),
                old=old.name,
                new=new.name,
                reason=self.reason or "-",
                back=back._get_html_link(),
                out=out._get_html_link(),
            )
        )
        return {"type": "ir.actions.act_window_close"}
