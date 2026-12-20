from odoo import Command, api, fields, models
from odoo.exceptions import UserError


class AtheraRentalWizard(models.TransientModel):
    _name = "athera.rental.wizard"
    _description = "Rental Pick-up or Return"

    order_id = fields.Many2one("sale.order", required=True, readonly=True, ondelete="cascade")
    company_id = fields.Many2one(related="order_id.company_id")
    currency_id = fields.Many2one(related="order_id.currency_id")
    mode = fields.Selection([("pickup", "Pick-up"), ("return", "Return")], required=True, readonly=True)
    line_ids = fields.One2many("athera.rental.wizard.line", "wizard_id", string="Lines")
    done_at = fields.Datetime(string="Date", default=fields.Datetime.now, required=True)
    condition_note = fields.Text(string="Condition Note")
    charge_late_fee = fields.Boolean(string="Charge Late Fee", default=True)
    refund_deposit = fields.Boolean(string="Refund Deposit", default=True)
    has_deposit = fields.Boolean(compute="_compute_has_deposit")
    is_late = fields.Boolean(compute="_compute_is_late")

    @api.depends("order_id")
    def _compute_has_deposit(self):
        for wizard in self:
            wizard.has_deposit = bool(
                wizard.order_id.order_line.filtered(lambda line: line.athera_rental_kind == "deposit")
            )

    @api.depends("done_at", "mode")
    def _compute_is_late(self):
        for wizard in self:
            order = wizard.order_id
            first = order.order_line.filtered("athera_is_rental")[:1]
            wizard.is_late = bool(
                wizard.mode == "return"
                and first
                and order.athera_return_date
                and wizard.done_at
                and order._athera_late_fee(first, wizard.done_at, 1)[0]
            )

    def _fill_lines(self):
        commands = []
        for line in self.order_id.order_line.filtered("athera_is_rental"):
            if self.mode == "pickup":
                todo = line.product_uom_qty - line.athera_qty_picked
                lots = line.athera_lot_ids - line.athera_picked_lot_ids
            else:
                todo = line.athera_qty_picked - line.athera_qty_returned
                lots = line.athera_picked_lot_ids - line.athera_returned_lot_ids
            if todo > 0:
                commands.append(
                    Command.create(
                        {"sale_line_id": line.id, "qty_todo": todo, "qty": todo, "lot_ids": [Command.set(lots.ids)]}
                    )
                )
        if not commands:
            raise UserError(
                self.env._("Nothing to pick up.") if self.mode == "pickup" else self.env._("Nothing to return.")
            )
        self.line_ids = commands

    def action_validate(self):
        self.ensure_one()
        order = self.order_id
        lines = self.line_ids.filtered(lambda line: line.qty > 0)
        if not lines:
            raise UserError(self.env._("Enter at least one quantity."))
        for line in lines:
            line._check()
        if self.mode == "pickup":
            self._validate_pickup(order, lines)
        else:
            self._validate_return(order, lines)
        if self.condition_note:
            order.message_post(body=self.condition_note)
        return {"type": "ir.actions.act_window_close"}

    def _validate_pickup(self, order, lines):
        stock_lines = lines.filtered(lambda line: line.sale_line_id.product_id.is_storable)
        if stock_lines:
            picking = order._athera_transfer(
                "pickup", [(line.sale_line_id, line.qty, line.lot_ids) for line in stock_lines]
            )
            order.message_post(body=self.env._("Picked up: %s", picking._get_html_link()))
        for line in lines:
            sale_line = line.sale_line_id
            sale_line.write(
                {
                    "athera_qty_picked": sale_line.athera_qty_picked + line.qty,
                    "athera_picked_lot_ids": [Command.link(lot.id) for lot in line.lot_ids],
                }
            )

    def _validate_return(self, order, lines):
        _rented, damaged = order.company_id._athera_rental_locations()
        good = [(line.sale_line_id, line.qty - line.qty_damaged, line.lot_ids - line.damaged_lot_ids) for line in lines]
        bad = [(line.sale_line_id, line.qty_damaged, line.damaged_lot_ids) for line in lines if line.qty_damaged]
        good = [move for move in good if move[1] > 0 and move[0].product_id.is_storable]
        bad = [move for move in bad if move[0].product_id.is_storable]
        for moves, dest in ((good, None), (bad, damaged)):
            if moves:
                picking = order._athera_transfer("return", moves, dest=dest)
                order.message_post(body=self.env._("Returned: %s", picking._get_html_link()))
        for line in lines:
            sale_line = line.sale_line_id
            sale_line.write(
                {
                    "athera_qty_returned": sale_line.athera_qty_returned + line.qty,
                    "athera_returned_lot_ids": [Command.link(lot.id) for lot in line.lot_ids],
                    "athera_last_return_date": self.done_at,
                }
            )
            if self.charge_late_fee or not self.env.user.has_group("athera_rental.group_manager"):
                fee, label = order._athera_late_fee(sale_line, self.done_at, line.qty)
                if fee:
                    order._athera_add_line("late", fee, label)
            if line.damage_fee:
                order._athera_add_line(
                    "damage",
                    line.damage_fee,
                    self.env._(
                        "Damage %(product)s: %(note)s",
                        product=sale_line.product_id.display_name,
                        note=line.damage_note or "-",
                    ),
                )
        if order.athera_rental_status == "returned":
            order.athera_late = False
            if self.refund_deposit:
                order._athera_refund_deposit()


class AtheraRentalWizardLine(models.TransientModel):
    _name = "athera.rental.wizard.line"
    _description = "Rental Pick-up or Return Line"

    wizard_id = fields.Many2one("athera.rental.wizard", required=True, ondelete="cascade")
    mode = fields.Selection(related="wizard_id.mode")
    sale_line_id = fields.Many2one("sale.order.line", required=True, readonly=True)
    product_id = fields.Many2one(related="sale_line_id.product_id")
    tracking = fields.Selection(related="sale_line_id.product_id.tracking")
    currency_id = fields.Many2one(related="wizard_id.currency_id")
    qty_todo = fields.Float(string="To Do", digits="Product Unit", readonly=True)
    qty = fields.Float(string="Quantity", digits="Product Unit")
    lot_ids = fields.Many2many("stock.lot", string="Serials", domain="[('product_id', '=', product_id)]")
    qty_damaged = fields.Float(string="Damaged", digits="Product Unit")
    damaged_lot_ids = fields.Many2many(
        "stock.lot",
        "athera_rental_wizard_line_damaged_lot_rel",
        string="Damaged Serials",
        domain="[('id', 'in', lot_ids)]",
    )
    damage_fee = fields.Monetary(string="Damage Fee")
    damage_note = fields.Char(string="Damage Note")

    def _check(self):
        self.ensure_one()
        sale_line = self.sale_line_id
        name = sale_line.product_id.display_name
        if self.qty > self.qty_todo:
            raise UserError(self.env._("%(product)s: at most %(qty)s.", product=name, qty=self.qty_todo))
        if self.qty_damaged > self.qty:
            raise UserError(self.env._("%s: more damaged than returned.", name))
        if self.tracking == "serial" and sale_line.product_id.is_storable:
            if len(self.lot_ids) != self.qty:
                raise UserError(self.env._("%s: pick one serial per unit.", name))
            if len(self.damaged_lot_ids) != self.qty_damaged:
                raise UserError(self.env._("%s: pick one serial per damaged unit.", name))
            if self.mode == "pickup":
                busy = self.lot_ids & (sale_line._athera_busy_lots() - sale_line.athera_lot_ids)
                rented, damaged = sale_line.company_id._athera_rental_locations()
                quants = (
                    self.env["stock.quant"]
                    .sudo()
                    .search(
                        [
                            ("lot_id", "in", self.lot_ids.ids),
                            ("quantity", ">", 0),
                            ("location_id.usage", "=", "internal"),
                        ]
                    )
                )
                away = self.lot_ids - quants.filtered(lambda q: q.location_id not in (rented | damaged)).lot_id
                if busy or away:
                    raise UserError(
                        self.env._("Serials not free to pick up: %s", ", ".join((busy | away).mapped("name")))
                    )
            else:
                wrong = self.lot_ids - (sale_line.athera_picked_lot_ids - sale_line.athera_returned_lot_ids)
                if wrong:
                    raise UserError(self.env._("Serials not out on this rental: %s", ", ".join(wrong.mapped("name"))))
