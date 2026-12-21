from odoo import api, fields, models


class SaleOrderLine(models.Model):
    _inherit = "sale.order.line"

    athera_rental_kind = fields.Selection(
        selection_add=[("km", "Extra Km"), ("fuel", "Fuel"), ("driver", "Driver"), ("overtime", "Driver Overtime")],
        ondelete={"km": "set null", "fuel": "set null", "driver": "set null", "overtime": "set null"},
    )
    athera_vehicle_id = fields.Many2one(
        "fleet.vehicle", string="Vehicle", copy=False, readonly=True, index="btree_not_null"
    )
    athera_fleet_warning = fields.Char(string="Vehicles", compute="_compute_athera_fleet_warning")

    def _athera_blocked_lots(self, start, end):
        """Serials of this product whose vehicle cannot be rented over [start, end]."""
        self.ensure_one()
        lots = (
            self.env["stock.lot"]
            .sudo()
            .with_context(active_test=False)
            .search([("product_id", "=", self.product_id.id), ("athera_vehicle_ids", "!=", False)])
        )
        return lots.filtered(lambda lot: lot.athera_vehicle_id._athera_block_reason(start, end))

    def _athera_busy_lots(self):
        busy = super()._athera_busy_lots()
        order = self.order_id
        if order.athera_pickup_date and order.athera_return_date:
            busy |= self._athera_blocked_lots(order.athera_pickup_date, order.athera_return_date)
        return busy

    def _athera_free_units(self, start, end):
        free = super()._athera_free_units(start, end)
        blocked = self._athera_blocked_lots(start, end) - super()._athera_busy_lots()
        if blocked:
            _rented, damaged = (self.company_id or self.env.company)._athera_rental_locations()
            quants = (
                self.env["stock.quant"]
                .sudo()
                .search(
                    [
                        ("lot_id", "in", blocked.ids),
                        ("quantity", ">", 0),
                        ("location_id.usage", "=", "internal"),
                        ("location_id", "!=", damaged.id),
                    ]
                )
            )
            free -= len(quants.lot_id)
        return free

    @api.depends(
        "product_id",
        "athera_is_rental",
        "athera_lot_ids",
        "order_id.athera_pickup_date",
        "order_id.athera_return_date",
    )
    def _compute_athera_fleet_warning(self):
        for line in self:
            order = line.order_id
            line.athera_fleet_warning = False
            if not line.athera_is_rental or not order.athera_pickup_date or not order.athera_return_date:
                continue
            start, end = order.athera_pickup_date, order.athera_return_date
            notes = [
                lot.athera_vehicle_id._athera_block_reason(start, end) for lot in line._athera_blocked_lots(start, end)
            ]
            notes += [
                lot.athera_vehicle_id._athera_warning(end) for lot in line.athera_lot_ids if lot.athera_vehicle_id
            ]
            line.athera_fleet_warning = "; ".join(note for note in notes if note) or False
