from odoo import api, models


class AtheraConsolidationReportHtml(models.AbstractModel):
    _name = "report.athera_consolidation.report_consolidation"
    _description = "Athera consolidation screen report"

    @api.model
    def _get_report_values(self, docids, data=None):
        data = data or {}
        statement = self.env["athera.consolidation.report.wizard"]._statement_for(data)
        group = self.env["athera.consolidation.group"].browse(data["group_id"])
        return {"doc_ids": docids, "statement": statement, "kind": data["report"], "currency": group.currency_id}


class AtheraConsolidationReportPdf(models.AbstractModel):
    _name = "report.athera_consolidation.report_consolidation_pdf"
    _inherit = "report.athera_consolidation.report_consolidation"
    _description = "Athera consolidation PDF report"
