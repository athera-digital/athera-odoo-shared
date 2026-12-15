from odoo import api, models


class AtheraL10nIdReportHtml(models.AbstractModel):
    _name = "report.athera_l10n_id_reports.report_financial_statement"
    _description = "Athera laba rugi / neraca screen report"

    @api.model
    def _get_report_values(self, docids, data=None):
        data = data or {}
        report = self.env["athera.l10n.id.report"]
        if data.get("report") == "balance_sheet":
            values = report.balance_sheet(data["date_to"], data.get("company_id"), data.get("compare_date_to"))
        else:
            values = report.profit_loss(
                data["date_from"],
                data["date_to"],
                data.get("company_id"),
                data.get("compare_date_from"),
                data.get("compare_date_to"),
            )
        currency = self.env["res.company"].browse(data.get("company_id") or self.env.company.id).currency_id
        return {"doc_ids": docids, "statement": values, "currency": currency}
