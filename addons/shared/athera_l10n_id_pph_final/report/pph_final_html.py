from odoo import api, models


class AtheraPphFinalHtml(models.AbstractModel):
    _name = "report.athera_l10n_id_pph_final.report_pph_final"
    _description = "Athera PPh Final UMKM screen report"

    @api.model
    def _get_report_values(self, docids, data=None):
        data = data or {}
        statement = self.env["athera.pph.final"].monthly(data.get("year"), data.get("company_id"))
        currency = self.env["res.company"].browse(data.get("company_id") or self.env.company.id).currency_id
        return {"doc_ids": docids, "statement": statement, "currency": currency}
