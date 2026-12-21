from odoo import Command, api, fields, models
from odoo.exceptions import UserError

from ..models.fleet_vehicle import FUEL_LEVELS


class AtheraRentalWizard(models.TransientModel):
    _inherit = "athera.rental.wizard"

    vehicle_line_ids = fields.One2many(
        "athera.rental.wizard.vehicle",
        "wizard_id",
        string="Vehicles",
        compute="_compute_vehicle_line_ids",
        store=True,
        readonly=False,
    )
    charge_fleet_fees = fields.Boolean(string="Charge Extra Km, Fuel and Overtime", default=True)

    @api.depends("line_ids.lot_ids")
    def _compute_vehicle_line_ids(self):
        for wizard in self:
            wanted = [
                (line.sale_line_id, lot) for line in wizard.line_ids for lot in line.lot_ids if lot.athera_vehicle_id
            ]
            keys = {(sale_line.id, lot.id) for sale_line, lot in wanted}
            current = {(vline.sale_line_id.id, vline.lot_id.id): vline for vline in wizard.vehicle_line_ids}
            commands = [Command.unlink(vline.id) for key, vline in current.items() if key not in keys]
            commands += [
                Command.create(wizard._vehicle_line_values(sale_line, lot))
                for sale_line, lot in wanted
                if (sale_line.id, lot.id) not in current
            ]
            if commands:
                wizard.vehicle_line_ids = commands

    def _vehicle_line_values(self, sale_line, lot):
        vehicle = lot.athera_vehicle_id
        values = {
            "sale_line_id": sale_line.id,
            "lot_id": lot.id,
            "vehicle_id": vehicle.id,
            "odometer": vehicle.odometer,
        }
        if self.mode == "return":
            pickup = vehicle._athera_pickup_log(sale_line)
            values.update(
                {
                    "pickup_odometer": pickup.value,
                    "pickup_fuel": pickup.athera_fuel or "8",
                    "fuel": pickup.athera_fuel or "8",
                }
            )
            values["odometer"] = max(vehicle.odometer, pickup.value)
        return values

    def action_validate(self):
        self.ensure_one()
        lots = self.line_ids.filtered(lambda line: line.qty > 0).lot_ids.filtered("athera_vehicle_id")
        for vline in self.vehicle_line_ids:
            if vline.lot_id not in lots:
                continue
            vline._check()
        missing = lots - self.vehicle_line_ids.lot_id
        if missing:
            raise UserError(self.env._("Enter odometer and fuel for: %s", ", ".join(missing.mapped("name"))))
        order = self.order_id
        vehicle_lines = self.vehicle_line_ids.filtered(lambda vline: vline.lot_id in lots)
        result = super().action_validate()
        vehicle_lines._log()
        if self.mode == "return":
            charge = self.charge_fleet_fees or not self.env.user.has_group("athera_rental.group_manager")
            order._athera_add_fleet_fees(vehicle_lines, self.done_at, charge)
        return result


class AtheraRentalWizardLine(models.TransientModel):
    _inherit = "athera.rental.wizard.line"

    def _check(self):
        super()._check()
        order = self.sale_line_id.order_id
        if self.mode == "pickup":
            for lot in self.lot_ids.filtered("athera_vehicle_id"):
                reason = lot.athera_vehicle_id._athera_block_reason(order.athera_pickup_date, order.athera_return_date)
                if reason:
                    raise UserError(self.env._("Vehicle not available: %s", reason))


class AtheraRentalWizardVehicle(models.TransientModel):
    _name = "athera.rental.wizard.vehicle"
    _description = "Rental Pick-up or Return Vehicle"

    wizard_id = fields.Many2one("athera.rental.wizard", required=True, ondelete="cascade")
    mode = fields.Selection(related="wizard_id.mode")
    sale_line_id = fields.Many2one("sale.order.line", required=True, readonly=True)
    lot_id = fields.Many2one("stock.lot", string="Unit", required=True, readonly=True)
    vehicle_id = fields.Many2one("fleet.vehicle", string="Vehicle", required=True, readonly=True)
    odometer = fields.Float(string="Odometer", digits=(16, 0))
    fuel = fields.Selection(FUEL_LEVELS, string="Fuel", default="8", required=True)
    pickup_odometer = fields.Float(string="Odometer at Pick-up", digits=(16, 0), readonly=True)
    pickup_fuel = fields.Selection(FUEL_LEVELS, string="Fuel at Pick-up", readonly=True)
    km_driven = fields.Float(string="Km Driven", digits=(16, 0), compute="_compute_km_driven")

    @api.depends("odometer", "pickup_odometer", "mode")
    def _compute_km_driven(self):
        for vline in self:
            vline.km_driven = max(vline.odometer - vline.pickup_odometer, 0) if vline.mode == "return" else 0

    def _check(self):
        self.ensure_one()
        last = self.vehicle_id.odometer
        if self.odometer <= 0:
            raise UserError(self.env._("%s: enter the odometer.", self.vehicle_id.display_name))
        if self.odometer < last or (self.mode == "return" and self.odometer < self.pickup_odometer):
            raise UserError(
                self.env._(
                    "%(vehicle)s: the odometer cannot be lower than %(last)s km.",
                    vehicle=self.vehicle_id.display_name,
                    last=int(max(last, self.pickup_odometer)),
                )
            )

    def _log(self):
        wizard = self.wizard_id
        day = fields.Date.context_today(wizard, wizard.done_at)
        self.env["fleet.vehicle.odometer"].sudo().create(
            [
                {
                    "vehicle_id": vline.vehicle_id.id,
                    "value": vline.odometer,
                    "date": day,
                    "driver_id": wizard.order_id.partner_id.id,
                    "athera_sale_line_id": vline.sale_line_id.id,
                    "athera_event": wizard.mode,
                    "athera_fuel": vline.fuel,
                    "athera_km_driven": vline.km_driven,
                }
                for vline in self
            ]
        )
