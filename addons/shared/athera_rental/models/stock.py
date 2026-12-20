from odoo import fields, models


class StockWarehouse(models.Model):
    _inherit = "stock.warehouse"

    athera_rental_out_type_id = fields.Many2one("stock.picking.type", string="Rental Pick-up Type", readonly=True)
    athera_rental_in_type_id = fields.Many2one("stock.picking.type", string="Rental Return Type", readonly=True)

    def _athera_rental_types(self):
        """Internal operation types for rental pick-ups and returns, created on first use."""
        self.ensure_one()
        if self.athera_rental_out_type_id and self.athera_rental_in_type_id:
            return self.athera_rental_out_type_id, self.athera_rental_in_type_id
        rented, _damaged = self.company_id._athera_rental_locations()
        Type = self.env["stock.picking.type"].sudo()
        Sequence = self.env["ir.sequence"].sudo()
        common = {"code": "internal", "warehouse_id": self.id, "company_id": self.company_id.id}

        def make(name, prefix, source, dest):
            sequence = Sequence.create(
                {
                    "name": f"{self.name} {name}",
                    "prefix": f"{self.code}/{prefix}/",
                    "padding": 5,
                    "company_id": self.company_id.id,
                }
            )
            return Type.create(
                {
                    **common,
                    "name": name,
                    "sequence_code": prefix,
                    "sequence_id": sequence.id,
                    "default_location_src_id": source.id,
                    "default_location_dest_id": dest.id,
                }
            )

        out_type = self.athera_rental_out_type_id or make(
            self.env._("Rental Pick-up"), "RENT-OUT", self.lot_stock_id, rented
        )
        in_type = self.athera_rental_in_type_id or make(
            self.env._("Rental Return"), "RENT-IN", rented, self.lot_stock_id
        )
        self.sudo().write({"athera_rental_out_type_id": out_type.id, "athera_rental_in_type_id": in_type.id})
        return out_type, in_type


class StockPicking(models.Model):
    _inherit = "stock.picking"

    athera_rental_order_id = fields.Many2one(
        "sale.order", string="Rental Order", index="btree_not_null", readonly=True, copy=False
    )


class StockLot(models.Model):
    _inherit = "stock.lot"

    athera_rental_line_count = fields.Integer(compute="_compute_athera_rental_line_count", string="Rentals")

    def _athera_rental_lines(self):
        return self.env["sale.order.line"].search(
            [("athera_picked_lot_ids", "in", self.ids), ("order_id.athera_is_rental", "=", True)]
        )

    def _compute_athera_rental_line_count(self):
        for lot in self:
            lot.athera_rental_line_count = len(lot._athera_rental_lines())

    def action_view_athera_rentals(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id("athera_rental.action_rental_orders")
        action["domain"] = [("id", "in", self._athera_rental_lines().order_id.ids)]
        action["context"] = {}
        return action
