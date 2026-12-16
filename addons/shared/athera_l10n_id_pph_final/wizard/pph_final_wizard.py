import io

import xlsxwriter

from odoo import _, fields, models
from odoo.tools.binary import BinaryBytes

from ..models.pph_final import MONTHS


class AtheraPphFinalWizard(models.TransientModel):
    _name = "athera.pph.final.wizard"
    _description = "Athera PPh Final UMKM"

    year = fields.Integer(
        string="Tahun pajak", required=True, default=lambda self: fields.Date.context_today(self).year
    )
    month = fields.Selection(
        [(str(i), name) for i, name in enumerate(MONTHS, start=1)],
        string="Bulan jurnal",
        default=lambda self: str(fields.Date.context_today(self).month),
    )
    company_id = fields.Many2one(
        "res.company", string="Perusahaan", required=True, default=lambda self: self.env.company
    )
    taxpayer_type = fields.Selection(related="company_id.athera_pph_final_type")
    start_year = fields.Integer(related="company_id.athera_pph_final_start_year")
    xlsx_file = fields.Binary(readonly=True, attachment=False)
    xlsx_name = fields.Char(readonly=True)

    def _data(self):
        self.ensure_one()
        return {"year": self.year, "company_id": self.company_id.id}

    def _statement(self):
        return self.env["athera.pph.final"].monthly(self.year, self.company_id.id)

    def action_show(self):
        self._statement()  # raise errors in the dialog, not on the report page
        return self.env.ref("athera_l10n_id_pph_final.action_report_pph_final").report_action(
            self, data=self._data(), config=False
        )

    def action_draft_entry(self):
        move_id = self.env["athera.pph.final"].create_draft_entry(self.year, int(self.month), self.company_id.id)
        return {
            "type": "ir.actions.act_window",
            "res_model": "account.move",
            "res_id": move_id,
            "view_mode": "form",
            "target": "current",
        }

    def action_xlsx(self):
        statement = self._statement()
        buffer = io.BytesIO()
        book = xlsxwriter.Workbook(buffer, {"in_memory": True})
        sheet = book.add_worksheet(statement["title"][:31])
        bold = book.add_format({"bold": True})
        money = book.add_format({"num_format": "#,##0.00"})
        money_bold = book.add_format({"num_format": "#,##0.00", "bold": True, "top": 1})
        sheet.write(0, 0, statement["title"], book.add_format({"bold": True, "font_size": 13}))
        sheet.write(
            1,
            0,
            f"{statement['company']} · {statement['taxpayer_type']} · {statement['currency']} · "
            f"{_('hanya entri berstatus Posted')}",
        )
        row = 2
        for warning in statement["warnings"]:
            sheet.write(row, 0, warning, book.add_format({"font_color": "#9C0006"}))
            row += 1
        row += 1
        heads = [_("Bulan"), _("Omzet"), _("Omzet kumulatif"), _("Bagian tidak dikenai"), _("DPP"), _("PPh Final 0,5%")]
        sheet.write_row(row, 0, heads, book.add_format({"bold": True, "bottom": 1}))
        header_row = row
        for line in statement["months"]:
            row += 1
            sheet.write(row, 0, line["label"])
            for col, key in enumerate(("turnover", "cumulative", "exempt", "tax_base", "tax"), start=1):
                sheet.write_number(row, col, line[key], money)
        row += 1
        sheet.write(row, 0, _("Total"), bold)
        totals = statement["totals"]
        for col, key in ((1, "turnover"), (3, "exempt"), (4, "tax_base"), (5, "tax")):
            sheet.write_number(row, col, totals[key], money_bold)
        sheet.set_column(0, 0, 14)
        sheet.set_column(1, 5, 20)
        sheet.freeze_panes(header_row + 1, 1)
        book.close()
        name = f"pph_final_{statement['year']}.xlsx"
        self.write({"xlsx_file": BinaryBytes(buffer.getvalue()), "xlsx_name": name})
        return {
            "type": "ir.actions.act_url",
            "target": "self",
            "url": f"/web/content/?model={self._name}&id={self.id}&field=xlsx_file"
            f"&filename_field=xlsx_name&download=true",
        }
