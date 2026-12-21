from odoo import api, fields, models


class HrEmployee(models.Model):
    _inherit = "hr.employee"

    athera_is_driver = fields.Boolean(string="Rental Driver", compute="_compute_athera_is_driver", store=True)
    athera_rental_count = fields.Integer(string="Driven Rentals", compute="_compute_athera_rental_count")

    @api.depends("category_ids")
    def _compute_athera_is_driver(self):
        tag = self.env.ref("athera_rental_fleet.employee_category_driver", raise_if_not_found=False)
        for employee in self:
            employee.athera_is_driver = bool(tag and tag in employee.category_ids)

    def _athera_rental_domain(self):
        return [("athera_is_rental", "=", True), ("athera_driver_ids", "in", self.ids)]

    def _compute_athera_rental_count(self):
        Order = self.env["sale.order"].sudo()
        for employee in self:
            employee.athera_rental_count = Order.search_count(employee._athera_rental_domain())

    def action_view_athera_rentals(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Rentals"),
            "res_model": "sale.order",
            "view_mode": "list,calendar,form",
            "domain": self._athera_rental_domain(),
            "context": {"create": False},
        }


class HrEmployeePublic(models.Model):
    _inherit = "hr.employee.public"

    athera_is_driver = fields.Boolean(string="Rental Driver", readonly=True)
