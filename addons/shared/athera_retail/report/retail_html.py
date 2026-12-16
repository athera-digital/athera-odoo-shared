from odoo import api, models


class AtheraRetailHtml(models.AbstractModel):
    _name = "report.athera_retail.report_retail"
    _description = "Athera retail screen report"

    @api.model
    def _get_report_values(self, docids, data=None):
        data = data or {}
        company_id = data.get("company_id")
        return {
            "doc_ids": docids,
            "values": self.env["athera.retail.report"].ppn_digunggung(
                data.get("year"), data.get("month"), company_id, data.get("config_ids")
            ),
            "currency": self.env["res.company"].browse(company_id or self.env.company.id).currency_id,
        }
