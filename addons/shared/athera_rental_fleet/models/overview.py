from datetime import timedelta

from odoo import fields, models

from .fleet_vehicle import BLOCKING_DOCUMENTS

DOCUMENTS = (*BLOCKING_DOCUMENTS, "athera_rental_fleet.service_type_insurance")

FLEET_FIGURES = ("vehicles_available", "vehicles_rented", "vehicles_service", "documents_expiring")


class AtheraRentalOverview(models.Model):
    _inherit = "athera.rental.overview"

    vehicles_available = fields.Integer(string="Vehicles Available", compute="_compute_fleet_figures")
    vehicles_rented = fields.Integer(string="Vehicles Out", compute="_compute_fleet_figures")
    vehicles_service = fields.Integer(string="Vehicles in Service", compute="_compute_fleet_figures")
    documents_expiring = fields.Integer(string="Documents Expiring in 30 Days", compute="_compute_fleet_figures")

    def _compute_fleet_figures(self):
        Vehicle = self.env["fleet.vehicle"].sudo()
        today = fields.Date.today()
        for rec in self:
            vehicles = Vehicle.search([("company_id", "=", rec.company_id.id), ("athera_lot_id", "!=", False)])
            statuses = vehicles.mapped("athera_rental_status")
            rec.vehicles_available = statuses.count("available")
            rec.vehicles_rented = statuses.count("rented")
            rec.vehicles_service = statuses.count("service") + statuses.count("documents")
            limit = today + timedelta(days=30)
            rec.documents_expiring = sum(
                1 for vehicle in vehicles if vehicle._athera_expired_documents(limit, DOCUMENTS)
            )

    def overview_figures(self):
        figures = super().overview_figures()
        for row, rec in zip(figures, self, strict=True):
            row.update({key: rec[key] for key in FLEET_FIGURES})
        return figures
