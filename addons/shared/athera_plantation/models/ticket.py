from odoo import Command, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

STATES = [("draft", "Draft"), ("done", "Confirmed"), ("cancel", "Cancelled")]


class AtheraPlantationPrice(models.Model):
    """Purchase price per kg of a crop for a period (e.g. harga TBS penetapan Disbun), entered by hand."""

    _name = "athera.plantation.price"
    _description = "Crop Purchase Price"
    _order = "date_from desc"

    name = fields.Char(compute="_compute_name", store=True)
    company_id = fields.Many2one("res.company", required=True, default=lambda self: self.env.company)
    currency_id = fields.Many2one(related="company_id.currency_id")
    crop_id = fields.Many2one("athera.plantation.crop", required=True)
    date_from = fields.Date(required=True)
    date_to = fields.Date(required=True)
    price = fields.Monetary(string="Price per kg", required=True)
    group_id = fields.Many2one(
        "res.partner.category", string="Farmer Group", help="Empty: every farmer. A group price wins over it."
    )
    purchase_ids = fields.One2many("purchase.order", "athera_price_id", string="Purchase Orders")
    purchase_count = fields.Integer(compute="_compute_purchase_count")
    note = fields.Char(help="E.g. the Disbun decision this price follows.")

    @api.depends("crop_id", "date_from", "date_to", "group_id")
    def _compute_name(self):
        for rec in self:
            group = f" · {rec.group_id.name}" if rec.group_id else ""
            rec.name = f"{rec.crop_id.name or ''} {rec.date_from or ''} – {rec.date_to or ''}{group}"

    def _compute_purchase_count(self):
        for rec in self:
            rec.purchase_count = len(rec.purchase_ids)

    @api.constrains("date_from", "date_to", "crop_id", "group_id", "company_id")
    def _check_dates(self):
        for rec in self:
            if rec.date_to < rec.date_from:
                raise ValidationError(self.env._("The period ends before it starts."))
            overlap = self.search_count(
                [
                    ("id", "!=", rec.id),
                    ("company_id", "=", rec.company_id.id),
                    ("crop_id", "=", rec.crop_id.id),
                    ("group_id", "=", rec.group_id.id),
                    ("date_from", "<=", rec.date_to),
                    ("date_to", ">=", rec.date_from),
                ]
            )
            if overlap:
                raise ValidationError(self.env._("Another price of this crop overlaps this period."))

    @api.model
    def _find(self, company, crop, partner, date):
        domain = [
            ("company_id", "=", company.id),
            ("crop_id", "=", crop.id),
            ("date_from", "<=", date),
            ("date_to", ">=", date),
        ]
        groups = partner.commercial_partner_id.category_id
        price = self.search([*domain, ("group_id", "in", groups.ids)], limit=1) if groups else self.browse()
        return price or self.search([*domain, ("group_id", "=", False)], limit=1)

    def action_open_purchases(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Farmer Purchases"),
            "res_model": "purchase.order",
            "view_mode": "list,form",
            "domain": [("athera_price_id", "=", self.id)],
        }

    def action_bill_all(self):
        orders = self.purchase_ids.filtered(lambda o: o.state == "purchase" and o.invoice_status == "to invoice")
        bills = orders.action_athera_farmer_bill(open_bill=False)
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Farmer Bills"),
            "res_model": "account.move",
            "view_mode": "list,form",
            "domain": [("id", "in", bills.ids)],
        }


class AtheraPlantationTicket(models.Model):
    """Weighbridge ticket: crop bought from a farmer (in) or delivered to a mill / buyer (out)."""

    _name = "athera.plantation.ticket"
    _description = "Weighbridge Ticket"
    _inherit = ["mail.thread"]
    _order = "date desc, id desc"
    _check_company_auto = True

    name = fields.Char(default="/", readonly=True, copy=False)
    company_id = fields.Many2one("res.company", required=True, default=lambda self: self.env.company, readonly=True)
    currency_id = fields.Many2one(related="company_id.currency_id")
    direction = fields.Selection([("in", "In (purchase)"), ("out", "Out (delivery)")], required=True, default="in")
    state = fields.Selection(STATES, default="draft", required=True, readonly=True, tracking=True, copy=False)
    date = fields.Datetime(string="Weighed In", required=True, default=fields.Datetime.now)
    date_out = fields.Datetime(string="Weighed Out")
    partner_id = fields.Many2one("res.partner", required=True, check_company=True, tracking=True)
    crop_id = fields.Many2one("athera.plantation.crop", required=True)
    plate = fields.Char(string="Truck Plate")
    driver = fields.Char()
    gross = fields.Float(string="Gross (kg)", digits=(16, 0))
    tare = fields.Float(string="Tare (kg)", digits=(16, 0))
    net = fields.Float(string="Net (kg)", compute="_compute_net", store=True, digits=(16, 0))
    sortasi_pct = fields.Float(string="Sortasi (%)", digits=(16, 2), help="Deduction for quality at the weighbridge.")
    sortasi_kg = fields.Float(string="Sortasi (kg)", compute="_compute_net", store=True, digits=(16, 0))
    net_final = fields.Float(string="Net after Sortasi (kg)", compute="_compute_net", store=True, digits=(16, 0))
    price_id = fields.Many2one("athera.plantation.price", string="Price Period", readonly=True, copy=False)
    price = fields.Monetary(string="Price per kg", readonly=True, copy=False)
    amount = fields.Monetary(compute="_compute_amount", store=True)
    purchase_id = fields.Many2one("purchase.order", string="Purchase Order", readonly=True, copy=False, index=True)
    purchase_line_id = fields.Many2one("purchase.order.line", readonly=True, copy=False)
    billed = fields.Boolean(compute="_compute_billed", store=True)
    sale_id = fields.Many2one(
        "sale.order", string="Sale Order", check_company=True, domain=[("state", "=", "sale")], index=True
    )
    sale_line_id = fields.Many2one("sale.order.line", readonly=True, copy=False, index=True)
    move_id = fields.Many2one("stock.move", string="Stock Move", readonly=True, copy=False)
    mill_net = fields.Float(string="Mill Net (kg)", digits=(16, 0), tracking=True)
    mill_grading_pct = fields.Float(string="Mill Grading (%)", digits=(16, 2), tracking=True)
    mill_net_final = fields.Float(
        string="Mill Net after Grading (kg)", compute="_compute_mill", store=True, digits=(16, 0)
    )
    shrink_kg = fields.Float(string="Shrink (kg)", compute="_compute_mill", store=True, digits=(16, 0))
    shrink_pct = fields.Float(
        string="Shrink (%)", compute="_compute_mill", store=True, digits=(16, 2), aggregator="avg"
    )
    note = fields.Text()

    @api.depends("gross", "tare", "sortasi_pct")
    def _compute_net(self):
        for rec in self:
            rec.net = max(rec.gross - rec.tare, 0.0)
            rec.sortasi_kg = round(rec.net * rec.sortasi_pct / 100.0)
            rec.net_final = rec.net - rec.sortasi_kg

    @api.depends("net_final", "price")
    def _compute_amount(self):
        for rec in self:
            rec.amount = rec.net_final * rec.price

    @api.depends("purchase_line_id.qty_invoiced")
    def _compute_billed(self):
        for rec in self:
            rec.billed = bool(rec.purchase_line_id) and rec.purchase_line_id.qty_invoiced >= rec.net_final

    @api.depends("mill_net", "mill_grading_pct", "net_final")
    def _compute_mill(self):
        for rec in self:
            if rec.mill_net:
                rec.mill_net_final = rec.mill_net - round(rec.mill_net * rec.mill_grading_pct / 100.0)
                rec.shrink_kg = rec.net_final - rec.mill_net_final
                rec.shrink_pct = 100.0 * rec.shrink_kg / rec.net_final if rec.net_final else 0.0
            else:
                rec.mill_net_final = rec.shrink_kg = rec.shrink_pct = 0.0

    @api.constrains("gross", "tare", "sortasi_pct", "mill_net", "mill_grading_pct")
    def _check_weights(self):
        for rec in self:
            if rec.tare > rec.gross:
                raise ValidationError(self.env._("The tare cannot be above the gross weight."))
            if not 0 <= rec.sortasi_pct < 100 or not 0 <= rec.mill_grading_pct < 100:
                raise ValidationError(self.env._("Deductions are a percentage between 0 and 100."))
            if min(rec.gross, rec.tare, rec.mill_net) < 0:
                raise ValidationError(self.env._("Weights cannot be negative."))

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su and (
            any(vals.get("state", "draft") != "draft" for vals in vals_list)
            or self.env.context.get("default_state", "draft") != "draft"
        ):
            raise AccessError(self.env._("The status is changed by the action buttons only."))
        for vals in vals_list:
            if vals.get("name", "/") == "/":
                company = self.env["res.company"].browse(vals.get("company_id")) or self.env.company
                vals["name"] = (
                    self.env["ir.sequence"].with_company(company).next_by_code("athera.plantation.ticket") or "/"
                )
        return super().create(vals_list)

    def write(self, vals):
        if "state" in vals and not self.env.su:
            raise AccessError(self.env._("The status is changed by the action buttons only."))
        locked = {"gross", "tare", "sortasi_pct", "partner_id", "crop_id", "direction", "sale_id"}
        if locked & set(vals) and any(rec.state == "done" for rec in self):
            raise UserError(self.env._("A confirmed ticket cannot change its weights or partner."))
        res = super().write(vals)
        if {"mill_net", "mill_grading_pct"} & set(vals):
            self.sale_line_id._compute_qty_delivered()
        return res

    def action_confirm(self):
        for rec in self.filtered(lambda r: r.state == "draft"):
            if rec.net_final <= 0:
                raise UserError(self.env._("Enter the gross and tare weight."))
            if not rec.crop_id.product_id:
                raise UserError(self.env._("Crop %s has no crop product.", rec.crop_id.name))
            if rec.direction == "in":
                rec._confirm_in()
            else:
                rec._confirm_out()
            rec.sudo().write({"state": "done", "date_out": rec.date_out or fields.Datetime.now()})
        return True

    def _confirm_in(self):
        self.ensure_one()
        day = fields.Datetime.context_timestamp(self, self.date).date()
        price = self.env["athera.plantation.price"]._find(self.company_id, self.crop_id, self.partner_id, day)
        if not price:
            raise UserError(self.env._("No purchase price of %(crop)s for %(day)s.", crop=self.crop_id.name, day=day))
        order = self.env["purchase.order"].search(
            [
                ("company_id", "=", self.company_id.id),
                ("partner_id", "=", self.partner_id.id),
                ("athera_price_id", "=", price.id),
                ("state", "=", "purchase"),
            ],
            limit=1,
        )
        if not order:
            order = self.env["purchase.order"].create(
                {
                    "partner_id": self.partner_id.id,
                    "company_id": self.company_id.id,
                    "athera_price_id": price.id,
                    "origin": price.name,
                }
            )
            order.button_confirm()
        product = self.crop_id.product_id
        order.write(
            {
                "order_line": [
                    Command.create(
                        {
                            "product_id": product.id,
                            "name": f"{product.display_name} · {self.name}",
                            "product_qty": self.net_final,
                            "price_unit": price.price,
                            "tax_ids": [Command.clear()],
                        }
                    )
                ]
            }
        )
        line = order.order_line.sorted("id")[-1]
        move = line.move_ids.filtered(lambda m: m.state not in ("done", "cancel"))[:1]
        if not move:
            raise UserError(self.env._("The receipt of %s was not created.", order.name))
        move.quantity = move.product_uom_qty
        move.picked = True
        move._action_done()
        self.write(
            {
                "price_id": price.id,
                "price": price.price,
                "purchase_id": order.id,
                "purchase_line_id": line.id,
                "move_id": move.id,
            }
        )

    def _confirm_out(self):
        self.ensure_one()
        if not self.sale_id:
            raise UserError(self.env._("Choose the sale order of the mill or buyer."))
        product = self.crop_id.product_id
        line = self.sale_id.order_line.filtered(lambda sol: sol.product_id == product)[:1]
        if not line:
            raise UserError(self.env._("Sale order %s has no line for this crop.", self.sale_id.name))
        move = line.move_ids.filtered(lambda m: m.state not in ("done", "cancel"))[:1]
        if not move:
            raise UserError(self.env._("Sale order %s has nothing left to deliver.", self.sale_id.name))
        move.quantity = self.net_final
        move.picked = True
        move._action_done(cancel_backorder=False)
        self.write({"sale_line_id": line.id, "move_id": move.id, "price": line.price_unit})
        line._compute_qty_delivered()

    def action_cancel(self):
        for rec in self:
            if rec.state == "done":
                raise UserError(
                    self.env._("A confirmed ticket cannot be cancelled; return the goods on its purchase or sale.")
                )
        self.sudo().state = "cancel"
        return True

    def action_draft(self):
        self.filtered(lambda r: r.state == "cancel").sudo().state = "draft"
        return True

    def unlink(self):
        if any(rec.state == "done" for rec in self):
            raise UserError(self.env._("A confirmed ticket cannot be deleted."))
        return super().unlink()
