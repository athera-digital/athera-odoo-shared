import io

import xlsxwriter

from odoo import _, fields, models
from odoo.tools.binary import BinaryBytes


class Athera3plStatementWizard(models.TransientModel):
    _name = "athera.3pl.statement.wizard"
    _description = "Stock statement per owner"

    partner_id = fields.Many2one("res.partner", string="Pelanggan (pemilik)", required=True)
    date_from = fields.Date(
        string="Dari", required=True, default=lambda self: fields.Date.context_today(self).replace(day=1)
    )
    date_to = fields.Date(string="Sampai", required=True, default=fields.Date.context_today)
    company_id = fields.Many2one(
        "res.company", string="Perusahaan", required=True, default=lambda self: self.env.company
    )
    warehouse_id = fields.Many2one(
        "stock.warehouse",
        string="Gudang",
        domain="[('company_id', '=', company_id)]",
        help="Kosongkan untuk semua gudang.",
    )
    file_data = fields.Binary(readonly=True, attachment=False)
    file_name = fields.Char(readonly=True)

    def _data(self):
        self.ensure_one()
        return {
            "partner_id": self.partner_id.id,
            "date_from": self.date_from.isoformat(),
            "date_to": self.date_to.isoformat(),
            "warehouse_id": self.warehouse_id.id or None,
            "company_id": self.company_id.id,
        }

    def action_show(self):
        self.env["athera.3pl.report"].stock_statement(**self._data())  # errors in the dialog
        return self.env.ref("athera_3pl.action_report_statement").report_action(self, data=self._data(), config=False)

    def action_xlsx(self):
        values = self.env["athera.3pl.report"].stock_statement(**self._data())
        buffer = io.BytesIO()
        book = xlsxwriter.Workbook(buffer, {"in_memory": True})
        head = book.add_format({"bold": True, "bottom": 1})
        number = book.add_format({"num_format": "#,##0.00"})
        bold = book.add_format({"num_format": "#,##0.00", "bold": True, "top": 1})
        sheet = book.add_worksheet("Stok Pemilik")
        sheet.write(0, 0, values["title"], book.add_format({"bold": True, "font_size": 13}))
        sheet.write(
            1,
            0,
            f"{values['company']} · {values['partner']} · {', '.join(values['warehouses'])} · "
            f"{values['date_from']} s/d {values['date_to']}",
        )
        columns = [_("Kode"), _("Produk"), _("Lot"), _("Satuan"), _("Awal"), _("Masuk"), _("Keluar"), _("Akhir")]
        sheet.write_row(3, 0, columns, head)
        row = 3
        keys = ("opening", "qty_in", "qty_out", "closing")
        for line in values["rows"]:
            row += 1
            sheet.write_row(row, 0, [line["default_code"], line["product"], line["lot"], line["uom"]])
            for col, key in enumerate(keys, start=4):
                sheet.write_number(row, col, line[key], number)
        row += 1
        sheet.write(row, 0, _("Total"))
        for col, key in enumerate(keys, start=4):
            sheet.write_number(row, col, values["totals"][key], bold)
        sheet.set_column(0, 0, 14)
        sheet.set_column(1, 1, 36)
        sheet.set_column(2, 7, 14)
        book.close()
        name = f"stok_{self.partner_id.id}_{self.date_from}_{self.date_to}.xlsx"
        self.write({"file_data": BinaryBytes(buffer.getvalue()), "file_name": name})
        return {
            "type": "ir.actions.act_url",
            "target": "self",
            "url": f"/web/content/?model={self._name}&id={self.id}&field=file_data"
            f"&filename_field=file_name&download=true",
        }
