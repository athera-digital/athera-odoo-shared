from odoo import models


class StockPickingBatch(models.Model):
    _name = "stock.picking.batch"
    _inherit = ["stock.picking.batch", "athera.barcode.mixin"]

    def _athera_bc_pickings(self):
        return self.picking_ids.filtered(lambda p: p.state not in ("done", "cancel")) or self.picking_ids

    def _athera_bc_type(self):
        return self.picking_type_id or self.picking_ids.picking_type_id[:1]

    def _athera_bc_done(self):
        return self.action_done()

    def action_athera_open_barcode(self):
        self.ensure_one()
        return self.env["athera.barcode"]._client_action({"screen": "batch", "id": self.id})
