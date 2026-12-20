from datetime import timedelta

from odoo import api, fields, models

KINDS = [("rental", "Rental"), ("deposit", "Deposit"), ("late", "Late Fee"), ("damage", "Damage Fee")]


class SaleOrderLine(models.Model):
    _inherit = "sale.order.line"

    athera_rental_kind = fields.Selection(KINDS, string="Rental Line", copy=False)
    athera_is_rental = fields.Boolean(
        string="Rented",
        compute="_compute_athera_is_rental",
        store=True,
        precompute=True,
        help="A rented product on a rental order.",
    )
    athera_qty_picked = fields.Float(string="Picked Up", digits="Product Unit", copy=False, readonly=True)
    athera_qty_returned = fields.Float(string="Returned", digits="Product Unit", copy=False, readonly=True)
    athera_lot_ids = fields.Many2many(
        "stock.lot",
        "athera_rental_line_reserved_lot_rel",
        string="Reserved Serials",
        domain="[('product_id', '=', product_id)]",
        copy=False,
    )
    athera_picked_lot_ids = fields.Many2many(
        "stock.lot", "athera_rental_line_picked_lot_rel", string="Serials Out", copy=False, readonly=True
    )
    athera_returned_lot_ids = fields.Many2many(
        "stock.lot", "athera_rental_line_returned_lot_rel", string="Serials Back", copy=False, readonly=True
    )
    athera_last_return_date = fields.Datetime(string="Last Return", copy=False, readonly=True)
    athera_price_breakdown = fields.Char(
        string="Price Breakdown", compute="_compute_athera_price_breakdown", store=True, precompute=True
    )
    athera_available_qty = fields.Float(
        string="Free Units", compute="_compute_athera_available_qty", digits="Product Unit"
    )
    athera_availability_warning = fields.Char(compute="_compute_athera_available_qty")

    @api.depends("order_id.athera_is_rental", "product_id.athera_rent_ok", "display_type", "athera_rental_kind")
    def _compute_athera_is_rental(self):
        for line in self:
            line.athera_is_rental = bool(
                line.order_id.athera_is_rental
                and line.product_id.athera_rent_ok
                and not line.display_type
                and line.athera_rental_kind in (False, "rental")
            )

    # ------------------------------------------------------------------ price

    @api.depends("order_id.athera_pickup_date", "order_id.athera_return_date", "athera_is_rental")
    def _compute_price_unit(self):
        return super()._compute_price_unit()

    def _get_display_price(self):
        if not self.athera_is_rental or not self.order_id._athera_rental_hours():
            return super()._get_display_price()
        order = self.order_id
        company = order.company_id or self.env.company
        currency = self.currency_id or company.currency_id
        price, _breakdown = self.product_id.product_tmpl_id._athera_rental_hours_price(
            order._athera_rental_hours(), currency, company, fields.Date.context_today(self)
        )
        rule = self.pricelist_item_id
        shows_discount = self.env["res.groups"]._is_feature_enabled("sale.group_discount_per_so_line")
        if rule and rule.compute_price in ("discount", "markup") and not shows_discount:
            # With visible discounts CE puts the pricelist discount in the line's Discount field instead.
            price = currency.round(price * (1 - (rule.price_discount or 0.0) / 100))
        return price

    @api.depends("product_id", "athera_is_rental", "order_id.athera_pickup_date", "order_id.athera_return_date")
    def _compute_athera_price_breakdown(self):
        for line in self:
            order = line.order_id
            hours = order._athera_rental_hours() if line.athera_is_rental else 0
            if not hours:
                line.athera_price_breakdown = False
                continue
            company = order.company_id or self.env.company
            _price, breakdown = line.product_id.product_tmpl_id._athera_rental_hours_price(
                hours, line.currency_id or company.currency_id, company, fields.Date.context_today(line)
            )
            line.athera_price_breakdown = " + ".join(f"{count} × {rule.display_name}" for rule, count in breakdown)

    # ------------------------------------------------------------------ invoicing and stock

    @api.depends("athera_is_rental")
    def _compute_qty_to_invoice(self):
        super()._compute_qty_to_invoice()
        # Rented units are invoiced on the ordered quantity, whatever the product's invoicing policy.
        for line in self.filtered(lambda line: line.athera_is_rental and line.state == "sale"):
            line.qty_to_invoice = line.product_uom_qty - line.qty_invoiced

    def _action_launch_stock_rule(self, **kwargs):
        # Rented items are never delivered: pick-up and return move them through the rental location.
        return super(
            SaleOrderLine, self.filtered(lambda line: not line.order_id.athera_is_rental)
        )._action_launch_stock_rule(**kwargs)

    def _prepare_invoice_line(self, **optional_values):
        values = super()._prepare_invoice_line(**optional_values)
        account = self.order_id.company_id.athera_rental_deposit_account_id
        if self.athera_rental_kind == "deposit" and account:
            values["account_id"] = account.id
        return values

    # ------------------------------------------------------------------ availability

    def _athera_booking_intervals(self, exclude=None):
        """(start, end, qty) blocks of confirmed rentals of this product, preparation time included."""
        self.ensure_one()
        now = fields.Datetime.now()
        domain = [
            ("product_id", "=", self.product_id.id),
            ("athera_is_rental", "=", True),
            ("state", "=", "sale"),
            ("order_id.athera_pickup_date", "!=", False),
            ("company_id", "=", (self.company_id or self.env.company).id),
        ]
        if exclude:
            domain.append(("id", "not in", exclude.ids))
        prep = timedelta(hours=self.product_id.athera_preparation_hours)
        intervals = []
        for line in self.sudo().search(domain):
            order = line.order_id
            out = line.product_uom_qty - line.athera_qty_returned
            if out > 0:
                end = max(order.athera_return_date, now) if line.athera_qty_picked else order.athera_return_date
                intervals.append((order.athera_pickup_date, end + prep, out))
            if line.athera_qty_returned and line.athera_last_return_date:
                intervals.append(
                    (order.athera_pickup_date, line.athera_last_return_date + prep, line.athera_qty_returned)
                )
        return intervals

    def _athera_total_units(self):
        """Units the company owns for renting: in the warehouses' stock and out on rent (damaged excluded)."""
        self.ensure_one()
        company = self.company_id or self.env.company
        rented, _damaged = company._athera_rental_locations()
        warehouses = self.env["stock.warehouse"].sudo().search([("company_id", "=", company.id)])
        locations = warehouses.lot_stock_id | rented
        quants = (
            self.env["stock.quant"]
            .sudo()
            .search([("product_id", "=", self.product_id.id), ("location_id", "child_of", locations.ids)])
        )
        return sum(quants.mapped("quantity"))

    def _athera_free_units(self, start, end):
        """Units free over [start, end + preparation] given the other confirmed rentals (peak overlap)."""
        self.ensure_one()
        end = end + timedelta(hours=self.product_id.athera_preparation_hours)
        events = []
        for b_start, b_end, qty in self._athera_booking_intervals(exclude=self._origin if self._origin.id else None):
            if b_start < end and b_end > start:
                events += [(max(b_start, start), qty), (min(b_end, end), -qty)]
        peak = current = 0.0
        for _when, delta in sorted(events, key=lambda event: (event[0], event[1])):
            current += delta
            peak = max(peak, current)
        return self._athera_total_units() - peak

    @api.depends(
        "product_id",
        "product_uom_qty",
        "athera_is_rental",
        "order_id.athera_pickup_date",
        "order_id.athera_return_date",
    )
    def _compute_athera_available_qty(self):
        for line in self:
            order = line.order_id
            line.athera_available_qty = 0.0
            line.athera_availability_warning = False
            if not line.athera_is_rental or not order.athera_pickup_date or not order.athera_return_date:
                continue
            if line.product_id.type != "consu" or not line.product_id.is_storable:
                continue
            free = line._athera_free_units(order.athera_pickup_date, order.athera_return_date)
            line.athera_available_qty = free
            if free < line.product_uom_qty:
                line.athera_availability_warning = self.env._(
                    "Only %(free)s unit(s) free for this period.", free=max(free, 0)
                )

    def _athera_busy_lots(self):
        """Serials of this product reserved or out on other confirmed rentals overlapping this order's period."""
        self.ensure_one()
        order = self.order_id
        prep = timedelta(hours=self.product_id.athera_preparation_hours)
        others = self.sudo().search(
            [
                ("id", "!=", self._origin.id or 0),
                ("product_id", "=", self.product_id.id),
                ("athera_is_rental", "=", True),
                ("state", "=", "sale"),
                ("order_id.athera_pickup_date", "<", order.athera_return_date + prep),
                ("order_id.athera_return_date", ">", order.athera_pickup_date - prep),
            ]
        )
        busy = others.athera_lot_ids | (others.athera_picked_lot_ids - others.athera_returned_lot_ids)
        return busy
