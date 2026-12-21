from odoo import fields, models
from odoo.exceptions import UserError

DESCRIPTION = "Plantation"


class AtheraPayslip(models.Model):
    _inherit = "athera.payslip"

    def _athera_plantation_wages(self):
        self.ensure_one()
        return (
            self.env["athera.plantation.wage"]
            .sudo()
            .search(
                [
                    ("company_id", "=", self.company_id.id),
                    ("employee_id", "=", self.employee_id.id),
                    ("date", ">=", self.date_from),
                    ("date", "<=", self.date_to),
                ]
            )
        )

    def action_compute(self):
        wage_component = self.env.ref("athera_plantation_payroll.component_piece_wage")
        premium_component = self.env.ref("athera_plantation_payroll.component_piece_premium")
        components = wage_component | premium_component
        for rec in self.filtered(lambda s: s.stage in ("draft", "computed")):
            rec.input_ids.filtered(lambda i: i.component_id in components).unlink()
            wages = rec._athera_plantation_wages()
            if not wages:
                continue
            versions = rec._athera_versions()
            if versions:
                structure = rec._athera_structure_for(versions[-1][2])
                missing = components - structure.component_ids
                if missing:
                    structure.sudo().component_ids = [fields.Command.link(c.id) for c in missing]
            amounts = {
                wage_component: sum(wages.mapped("wage")),
                premium_component: sum(wages.mapped("premium")) - sum(wages.mapped("penalty")),
            }
            rec.input_ids = [
                fields.Command.create({"component_id": component.id, "amount": amount, "description": DESCRIPTION})
                for component, amount in amounts.items()
                if amount
            ]
        return super().action_compute()


class AtheraPlantationHarvest(models.Model):
    _inherit = "athera.plantation.harvest"

    def _check_payroll_open(self):
        paid = (
            self.env["athera.payslip"]
            .sudo()
            .search_count(
                [
                    ("company_id", "=", self.company_id.id),
                    ("employee_id", "in", self.wage_ids.employee_id.ids),
                    ("date_from", "<=", self.date),
                    ("date_to", ">=", self.date),
                    ("stage", "=", "confirmed"),
                ]
            )
        )
        if paid:
            raise UserError(self.env._("The piece-rate pay of this sheet is already on a confirmed payslip."))
        return super()._check_payroll_open()
