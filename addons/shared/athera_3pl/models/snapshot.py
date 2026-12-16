from odoo import api, fields, models
from odoo.tools import float_round

from .contract import local_tz, outermost


class Athera3plSnapshot(models.Model):
    _name = "athera.3pl.snapshot"
    _description = "3PL end-of-day stock snapshot of one customer"
    _order = "date desc, contract_id"

    contract_id = fields.Many2one("athera.3pl.contract", string="Kontrak", required=True, ondelete="cascade")
    partner_id = fields.Many2one(related="contract_id.partner_id", store=True)
    company_id = fields.Many2one(related="contract_id.company_id", store=True)
    date = fields.Date(string="Tanggal", required=True)
    pallets = fields.Integer(string="Palet")
    volume = fields.Float(string="Volume (m³)", digits=(16, 3))
    locations = fields.Integer(string="Lokasi")

    _contract_date_uniq = models.Constraint("UNIQUE(contract_id, date)", "Satu snapshot per kontrak per hari.")

    @api.model
    def _measure(self, contract):
        quants = self.env["stock.quant"].search(
            [
                ("owner_id", "=", contract.partner_id.id),
                ("location_id", "in", contract._internal_locations().ids),
                ("quantity", ">", 0),
            ]
        )
        m3 = self.env.ref("uom.product_uom_cubic_meter")
        volume_uom = self.env["product.template"]._get_volume_uom_id_from_ir_config_parameter()
        volume = sum(quant.quantity * quant.product_id.volume for quant in quants)
        if volume_uom != m3:
            volume = volume_uom._compute_quantity(volume, m3, round=False)
        return {
            "pallets": len({outermost(quant.package_id).id for quant in quants if quant.package_id}),
            "volume": float_round(volume, precision_digits=3),
            "locations": len(quants.location_id),
        }

    @api.model
    def take_snapshots(self, day=None, contracts=None):
        """Record today's (or ``day``'s) stock of every running contract; a second run updates the record."""
        day = fields.Date.to_date(day) or fields.Datetime.now().astimezone(local_tz(self.env)).date()
        contracts = contracts if contracts is not None else self.env["athera.3pl.contract"].search([])
        snapshots = self.browse()
        for contract in contracts.filtered(lambda c: c._period(day, day)):
            values = self._measure(contract)
            snapshot = self.search([("contract_id", "=", contract.id), ("date", "=", day)])
            if snapshot:
                snapshot.write(values)
            else:
                snapshot = self.create({"contract_id": contract.id, "date": day, **values})
            snapshots |= snapshot
        return snapshots

    def action_take_today(self):
        self.take_snapshots()
