from odoo import api, models


class Athera3plStatementHtml(models.AbstractModel):
    _name = "report.athera_3pl.report_statement"
    _description = "Athera 3PL stock statement screen"

    @api.model
    def _get_report_values(self, docids, data=None):
        data = data or {}
        keys = ("partner_id", "date_from", "date_to", "warehouse_id", "company_id")
        values = self.env["athera.3pl.report"].stock_statement(**{key: data.get(key) for key in keys})
        return {"doc_ids": docids, "values": values}
