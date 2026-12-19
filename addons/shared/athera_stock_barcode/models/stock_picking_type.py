from odoo import api, fields, models

SCAN_RULE = [("no", "No"), ("optional", "Optional"), ("mandatory", "Mandatory")]


class StockPickingType(models.Model):
    _inherit = "stock.picking.type"

    athera_scan_source = fields.Selection(
        SCAN_RULE,
        string="Scan Source Location",
        compute="_compute_athera_scan_rules",
        store=True,
        readonly=False,
        help="Mandatory: products can only be scanned after a source location.",
    )
    athera_scan_dest = fields.Selection(
        SCAN_RULE,
        string="Scan Destination Location",
        compute="_compute_athera_scan_rules",
        store=True,
        readonly=False,
        help="Mandatory: every scanned line needs a destination location scan before validating.",
    )
    athera_restrict_product = fields.Boolean(
        string="Only Products in the Document", help="Refuse scanned products that are not in the transfer."
    )
    athera_full_scan = fields.Boolean(
        string="Every Line Must Be Scanned", help="Validate only when every line is fully scanned."
    )
    athera_require_lot = fields.Boolean(
        string="Lot/Serial Must Be Scanned", help="Tracked products count only after their lot or serial is scanned."
    )
    athera_show_reserved_lots = fields.Boolean(string="Show Reserved Lots", default=True)

    @api.depends("code")
    def _compute_athera_scan_rules(self):
        for picking_type in self:
            code = picking_type.code
            picking_type.athera_scan_source = "optional" if code in ("outgoing", "internal") else "no"
            picking_type.athera_scan_dest = "optional" if code in ("incoming", "internal") else "no"

    def action_athera_open_barcode(self):
        return self.env["athera.barcode"]._client_action({"screen": "type", "type_id": self.id})

    def action_athera_print_barcodes(self):
        return self.env.ref("athera_stock_barcode.action_report_picking_type_barcodes").report_action(self)
