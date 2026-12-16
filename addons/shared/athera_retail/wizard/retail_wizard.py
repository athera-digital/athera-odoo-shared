import io

import xlsxwriter

from odoo import _, fields, models
from odoo.tools.binary import BinaryBytes

from odoo.addons.athera_l10n_id_pph_final.models.pph_final import MONTHS


class AtheraRetailWizard(models.TransientModel):
    _name = "athera.retail.wizard"
    _description = "Athera PPN digunggung (POS)"

    year = fields.Integer(string="Tahun", required=True, default=lambda self: fields.Date.context_today(self).year)
    month = fields.Selection(
        [(str(i), name) for i, name in enumerate(MONTHS, start=1)],
        string="Masa",
        required=True,
        default=lambda self: str(fields.Date.context_today(self).month),
    )
    company_id = fields.Many2one(
        "res.company", string="Perusahaan", required=True, default=lambda self: self.env.company
    )
    config_ids = fields.Many2many(
        "pos.config",
        string="Toko (POS)",
        domain="[('company_id', '=', company_id)]",
        help="Kosongkan untuk semua toko.",
    )
    file_data = fields.Binary(readonly=True, attachment=False)
    file_name = fields.Char(readonly=True)

    def _data(self):
        self.ensure_one()
        return {
            "year": self.year,
            "month": int(self.month),
            "company_id": self.company_id.id,
            "config_ids": self.config_ids.ids,
        }

    def _values(self):
        return self.env["athera.retail.report"].ppn_digunggung(**self._data())

    def _download(self, content, name):
        self.write({"file_data": BinaryBytes(content), "file_name": name})
        return {
            "type": "ir.actions.act_url",
            "target": "self",
            "url": f"/web/content/?model={self._name}&id={self.id}&field=file_data"
            f"&filename_field=file_name&download=true",
        }

    def action_show(self):
        self._values()  # raise errors in the dialog, not on the report page
        return self.env.ref("athera_retail.action_report_retail").report_action(self, data=self._data(), config=False)

    def action_xml(self):
        xml = self.env["athera.retail.report"].ppn_digunggung_xml(**self._data())
        return self._download(xml.encode(), f"ppn_digunggung_{self.year}_{int(self.month):02d}.xml")

    def action_xlsx(self):
        values = self._values()
        buffer = io.BytesIO()
        book = xlsxwriter.Workbook(buffer, {"in_memory": True})
        bold = book.add_format({"bold": True})
        head = book.add_format({"bold": True, "bottom": 1})
        money = book.add_format({"num_format": "#,##0"})
        money_bold = book.add_format({"num_format": "#,##0", "bold": True, "top": 1})
        sheet = book.add_worksheet("PPN Digunggung")
        sheet.write(0, 0, values["title"], book.add_format({"bold": True, "font_size": 13}))
        sheet.write(1, 0, f"{values['company']} · NPWP {values['npwp']} · {values['currency']}")
        columns = [
            _("Tanggal"),
            _("Toko"),
            _("Kode"),
            _("Lampiran"),
            _("Barang/Jasa"),
            _("Nomor"),
            _("DPP/Harga Jual"),
            _("DPP Nilai Lain"),
            _("PPN"),
            _("PPnBM"),
            _("Pajak di POS"),
        ]
        sheet.write_row(3, 0, columns, head)
        row = 3
        for line in values["rows"]:
            row += 1
            sheet.write_row(
                row,
                0,
                [line["date"], line["shop"], line["trx_code"], line["lampiran"], line["good_service"], line["serial"]],
            )
            for col, key in enumerate(("base", "other_base", "vat", "stlg", "booked_tax"), start=6):
                sheet.write_number(row, col, line[key], money)
        row += 1
        sheet.write(row, 0, _("Total"), bold)
        for col, key in enumerate(("base", "other_base", "vat", "stlg", "booked_tax"), start=6):
            sheet.write_number(row, col, values["totals"][key], money_bold)
        row += 2
        sheet.write(row, 0, _("Pesanan POS yang sudah diinvoice (lewat e-Faktur): %s", values["invoiced_left_out"]))
        for warning in values["warnings"]:
            row += 1
            sheet.write(row, 0, warning)
        sheet.set_column(0, 0, 12)
        sheet.set_column(1, 1, 24)
        sheet.set_column(2, 5, 12)
        sheet.set_column(6, 10, 16)
        book.close()
        return self._download(buffer.getvalue(), f"ppn_digunggung_{self.year}_{int(self.month):02d}.xlsx")
