from odoo import api, models


class AtheraFnbHtml(models.AbstractModel):
    _name = "report.athera_fnb.report_fnb"
    _description = "Athera FnB screen report"

    @api.model
    def _get_report_values(self, docids, data=None):
        data = data or {}
        report = self.env["athera.fnb.report"]
        company_id = data.get("company_id")
        return {
            "doc_ids": docids,
            "pbjt": report.pbjt_monthly(data.get("year"), company_id),
            "food": report.food_cost(data.get("date_from"), data.get("date_to"), company_id),
            "currency": self.env["res.company"].browse(company_id or self.env.company.id).currency_id,
        }
