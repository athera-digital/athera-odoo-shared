from odoo import fields, models


class StockMoveLine(models.Model):
    _inherit = "stock.move.line"

    athera_qty_scanned = fields.Float(string="Scanned Quantity", digits="Product Unit", copy=False)
    athera_dest_scanned = fields.Boolean(string="Destination Scanned", copy=False)
