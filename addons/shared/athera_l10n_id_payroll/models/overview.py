from odoo import fields, models


class AtheraPayrollOverview(models.Model):
    _inherit = "athera.payroll.overview"

    pph21 = fields.Monetary(string="PPh 21", compute="_compute_figures")
    bpjs_employer = fields.Monetary(string="BPJS (Company)", compute="_compute_figures")
    bpjs_employee = fields.Monetary(string="BPJS (Employees)", compute="_compute_figures")

    def _compute_figures(self):
        super()._compute_figures()
        employer = ("JHT_ER", "JKK_ER", "JKM_ER", "JP_ER", "KES_ER")
        employee = ("JHT_EE", "JP_EE", "KES_EE")
        for rec in self:
            lines = rec.run_id.slip_ids.filtered(lambda s: s.state != "cancel").line_ids
            rec.pph21 = sum(lines.filtered(lambda line: line.code == "PPH21").mapped("amount"))
            rec.bpjs_employer = sum(lines.filtered(lambda line: line.code in employer).mapped("amount"))
            rec.bpjs_employee = sum(lines.filtered(lambda line: line.code in employee).mapped("amount"))

    def _athera_figures(self):
        return super()._athera_figures() + ["pph21", "bpjs_employer", "bpjs_employee"]
