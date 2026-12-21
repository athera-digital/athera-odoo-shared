from datetime import datetime, time

from odoo import api, fields, models
from odoo.exceptions import ValidationError
from odoo.tools import format_date

BLOCKING_DOCUMENTS = ("athera_rental_fleet.service_type_stnk", "athera_rental_fleet.service_type_kir")
FUEL_LEVELS = [(str(eighth), f"{eighth}/8") for eighth in range(9)]
RENTAL_STATUSES = [
    ("available", "Available"),
    ("rented", "Out on Rent"),
    ("service", "In Service"),
    ("documents", "Documents Expired"),
]


class FleetVehicle(models.Model):
    _inherit = "fleet.vehicle"

    athera_lot_id = fields.Many2one(
        "stock.lot",
        string="Rental Unit",
        copy=False,
        index="btree_not_null",
        tracking=True,
        domain="[('product_id.athera_rent_ok', '=', True), ('product_id.tracking', '=', 'serial'),"
        " ('company_id', 'in', [company_id, False])]",
        help="Serial of the rental product that stands for this vehicle on rental orders.",
    )
    athera_rental_product_id = fields.Many2one(related="athera_lot_id.product_id", string="Rental Product")
    athera_rental_status = fields.Selection(
        RENTAL_STATUSES,
        string="Rental Status",
        compute="_compute_athera_rental_status",
        search="_search_athera_rental_status",
    )
    athera_rental_count = fields.Integer(string="Rentals", compute="_compute_athera_rental_figures")
    athera_utilisation_month = fields.Float(
        string="Utilisation This Month (%)", compute="_compute_athera_rental_figures"
    )

    _athera_lot_unique = models.Constraint("UNIQUE(athera_lot_id)", "A rental unit belongs to one vehicle only.")

    @api.constrains("athera_lot_id", "company_id")
    def _check_athera_lot(self):
        for vehicle in self.filtered("athera_lot_id"):
            lot = vehicle.athera_lot_id
            if not lot.product_id.athera_rent_ok or lot.product_id.tracking != "serial":
                raise ValidationError(self.env._("%s: pick a serial of a rental product.", vehicle.display_name))
            if lot.company_id and vehicle.company_id and lot.company_id != vehicle.company_id:
                raise ValidationError(
                    self.env._("%s: the rental unit belongs to another company.", vehicle.display_name)
                )

    # ------------------------------------------------------------------ availability

    def _athera_documents(self, xmlids):
        self.ensure_one()
        types = [self.env.ref(xmlid, raise_if_not_found=False) for xmlid in xmlids]
        contracts = (
            self.env["fleet.vehicle.log.contract"]
            .sudo()
            .search(
                [
                    ("vehicle_id", "=", self.id),
                    ("cost_subtype_id", "in", [t.id for t in types if t]),
                    ("state", "!=", "closed"),
                ]
            )
        )
        return [(t, contracts.filtered(lambda c, t=t: c.cost_subtype_id == t)) for t in types if t]

    def _athera_expired_documents(self, day, xmlids=BLOCKING_DOCUMENTS):
        """Labels of documents (STNK, KIR…) whose last expiry is before `day`; a missing document is not checked."""
        labels = []
        for doc_type, contracts in self._athera_documents(xmlids):
            dates = contracts.mapped("expiration_date")
            if contracts and (False not in dates) and max(dates) < day:
                labels.append(
                    self.env._("%(doc)s expires %(date)s", doc=doc_type.name, date=format_date(self.env, max(dates)))
                )
        return labels

    def _athera_block_reason(self, start, end):
        """Why the vehicle cannot be rented over [start, end] (datetimes), or False."""
        self.ensure_one()
        start_day, end_day = start.date(), end.date()
        if not self.active or (self.write_off_date and self.write_off_date <= end_day):
            return self.env._("%s: written off", self.display_name)
        services = (
            self.env["fleet.vehicle.log.services"]
            .sudo()
            .search([("vehicle_id", "=", self.id), ("state", "in", ("new", "running"))])
        )
        for service in services:
            begin = service.date_from or service.date
            stop = service.date_to or begin
            if service.state == "running" or (begin and begin <= end_day and stop >= start_day):
                return self.env._("%s: in service", self.display_name)
        expired = self._athera_expired_documents(end_day)
        if expired:
            return f"{self.display_name}: {', '.join(expired)}"
        return False

    def _athera_warning(self, end):
        """Non-blocking warning: insurance missing or expiring before `end`."""
        self.ensure_one()
        documents = self._athera_documents(["athera_rental_fleet.service_type_insurance"])
        if not documents:
            return False
        contracts = documents[0][1]
        if not contracts:
            return self.env._("%s: no insurance", self.display_name)
        expired = self._athera_expired_documents(end.date(), ["athera_rental_fleet.service_type_insurance"])
        return f"{self.display_name}: {expired[0]}" if expired else False

    # ------------------------------------------------------------------ status

    def _athera_out_lots(self):
        """Serials now in a company's Rented location."""
        companies = self.env["res.company"].sudo().search([("athera_rental_location_id", "!=", False)])
        quants = (
            self.env["stock.quant"]
            .sudo()
            .search([("location_id", "in", companies.athera_rental_location_id.ids), ("quantity", ">", 0)])
        )
        return quants.lot_id

    def _compute_athera_rental_status(self):
        now = fields.Datetime.now()
        out = self._athera_out_lots()
        for vehicle in self:
            reason_today = vehicle._origin.id and vehicle._athera_block_reason(now, now)
            if vehicle.athera_lot_id and vehicle.athera_lot_id in out:
                vehicle.athera_rental_status = "rented"
            elif reason_today and vehicle._athera_expired_documents(now.date()):
                vehicle.athera_rental_status = "documents"
            elif reason_today:
                vehicle.athera_rental_status = "service"
            else:
                vehicle.athera_rental_status = "available"

    def _search_athera_rental_status(self, operator, value):
        if operator not in ("=", "in"):
            return NotImplemented
        values = {value} if operator == "=" else set(value)
        vehicles = self.with_context(active_test=False).search([("athera_lot_id", "!=", False)])
        ids = [vehicle.id for vehicle in vehicles if vehicle.athera_rental_status in values]
        return [("id", "in", ids)]

    def _athera_rental_lines(self):
        self.ensure_one()
        if not self.athera_lot_id:
            return self.env["sale.order.line"]
        return self.athera_lot_id._athera_rental_lines()

    def _compute_athera_rental_figures(self):
        now = fields.Datetime.now()
        month_start = datetime.combine(fields.Date.today().replace(day=1), time.min)
        elapsed = (now - month_start).total_seconds()
        for vehicle in self:
            lines = vehicle._origin.id and vehicle._athera_rental_lines() or self.env["sale.order.line"]
            vehicle.athera_rental_count = len(lines.order_id)
            used = 0.0
            for order in lines.filtered(lambda line: line.state == "sale").order_id:
                start = max(order.athera_pickup_date, month_start)
                stop = min(order.athera_return_date, now)
                used += max((stop - start).total_seconds(), 0)
            vehicle.athera_utilisation_month = 100.0 * used / elapsed if elapsed > 0 else 0.0

    def action_view_athera_rentals(self):
        self.ensure_one()
        return self.athera_lot_id.action_view_athera_rentals()

    def _athera_pickup_log(self, sale_line):
        self.ensure_one()
        return (
            self.env["fleet.vehicle.odometer"]
            .sudo()
            .search(
                [
                    ("vehicle_id", "=", self.id),
                    ("athera_sale_line_id", "=", sale_line.id),
                    ("athera_event", "=", "pickup"),
                ],
                order="id desc",
                limit=1,
            )
        )

    def action_athera_create_unit(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Create Rental Unit"),
            "res_model": "athera.rental.fleet.unit.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {"default_vehicle_id": self.id},
        }


class FleetVehicleOdometer(models.Model):
    _inherit = "fleet.vehicle.odometer"

    athera_sale_line_id = fields.Many2one(
        "sale.order.line", string="Rental Line", index="btree_not_null", readonly=True
    )
    athera_order_id = fields.Many2one(related="athera_sale_line_id.order_id", string="Rental Order", store=True)
    athera_event = fields.Selection([("pickup", "Pick-up"), ("return", "Return")], string="Rental Event", readonly=True)
    athera_fuel = fields.Selection(FUEL_LEVELS, string="Fuel", readonly=True)
    athera_km_driven = fields.Float(string="Km Driven", readonly=True, aggregator="sum")


class StockLot(models.Model):
    _inherit = "stock.lot"

    athera_vehicle_ids = fields.One2many("fleet.vehicle", "athera_lot_id", string="Vehicles")
    athera_vehicle_id = fields.Many2one("fleet.vehicle", string="Vehicle", compute="_compute_athera_vehicle_id")

    @api.depends("athera_vehicle_ids")
    def _compute_athera_vehicle_id(self):
        for lot in self:
            lot.athera_vehicle_id = lot.with_context(active_test=False).athera_vehicle_ids[:1]
