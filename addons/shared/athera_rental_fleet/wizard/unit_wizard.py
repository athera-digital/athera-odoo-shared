from odoo import api, fields, models
from odoo.exceptions import UserError


class AtheraRentalFleetUnitWizard(models.TransientModel):
    _name = "athera.rental.fleet.unit.wizard"
    _description = "Create Rental Unit for a Vehicle"

    vehicle_id = fields.Many2one("fleet.vehicle", required=True, readonly=True)
    company_id = fields.Many2one(related="vehicle_id.company_id")
    product_id = fields.Many2one(
        "product.product",
        string="Rental Product",
        required=True,
        domain="[('athera_rent_ok', '=', True), ('is_storable', '=', True), ('tracking', '=', 'serial'),"
        " ('company_id', 'in', [company_id, False])]",
    )
    name = fields.Char(
        string="Serial", required=True, compute="_compute_name", store=True, readonly=False, precompute=True
    )
    location_id = fields.Many2one(
        "stock.location",
        string="Location",
        required=True,
        domain="[('usage', '=', 'internal'), ('company_id', 'in', [company_id, False])]",
        compute="_compute_location_id",
        precompute=True,
        store=True,
        readonly=False,
    )

    @api.depends("vehicle_id")
    def _compute_name(self):
        for wizard in self:
            wizard.name = wizard.vehicle_id.license_plate or wizard.vehicle_id.name

    @api.depends("vehicle_id")
    def _compute_location_id(self):
        for wizard in self:
            company = wizard.vehicle_id.company_id or self.env.company
            warehouse = self.env["stock.warehouse"].search([("company_id", "=", company.id)], limit=1)
            wizard.location_id = warehouse.lot_stock_id

    def action_create(self):
        self.ensure_one()
        vehicle = self.vehicle_id
        if vehicle.athera_lot_id:
            raise UserError(self.env._("%s already has a rental unit.", vehicle.display_name))
        company = vehicle.company_id or self.env.company
        lot = self.env["stock.lot"].create(
            {"name": self.name, "product_id": self.product_id.id, "company_id": company.id}
        )
        quant = (
            self.env["stock.quant"]
            .with_context(inventory_mode=True)
            .create(
                {
                    "product_id": self.product_id.id,
                    "location_id": self.location_id.id,
                    "lot_id": lot.id,
                    "inventory_quantity": 1,
                }
            )
        )
        quant.action_apply_inventory()
        vehicle.athera_lot_id = lot
        return {"type": "ir.actions.act_window_close"}
