from odoo import fields, models


class StockPicking(models.Model):
    _name = "stock.picking"
    _inherit = ["stock.picking", "athera.barcode.mixin"]

    athera_scan_validated = fields.Boolean(string="Validated by Scan", copy=False, readonly=True)
    athera_scan_user_id = fields.Many2one("res.users", string="Scanned By", copy=False, readonly=True)
    athera_scan_date = fields.Datetime(string="Scan Date", copy=False, readonly=True)

    def _athera_bc_pickings(self):
        return self

    def _athera_bc_type(self):
        return self.picking_type_id

    def _athera_bc_done(self):
        return self.button_validate()

    def _action_done(self):
        res = super()._action_done()
        if self.env.context.get("athera_barcode_validate"):
            self.filtered(lambda p: p.state == "done").write(
                {
                    "athera_scan_validated": True,
                    "athera_scan_user_id": self.env.uid,
                    "athera_scan_date": fields.Datetime.now(),
                }
            )
        return res

    def action_athera_open_barcode(self):
        self.ensure_one()
        return self.env["athera.barcode"]._client_action({"screen": "picking", "id": self.id})
