import io

import xlsxwriter

from odoo import _, fields, models
from odoo.tools.binary import BinaryBytes


class AtheraLaundryCostWizard(models.TransientModel):
    _name = "athera.laundry.cost.wizard"
    _description = "Laundry consumable cost per kg"

    date_from = fields.Date(
        string="Dari", required=True, default=lambda self: fields.Date.context_today(self).replace(day=1)
    )
    date_to = fields.Date(string="Sampai", required=True, default=fields.Date.context_today)
    company_id = fields.Many2one(
        "res.company", string="Perusahaan", required=True, default=lambda self: self.env.company
    )
    file_data = fields.Binary(readonly=True, attachment=False)
    file_name = fields.Char(readonly=True)

    def _data(self):
        self.ensure_one()
        return {
            "date_from": self.date_from.isoformat(),
            "date_to": self.date_to.isoformat(),
            "company_id": self.company_id.id,
        }

    def _values(self):
        return self.env["athera.laundry.report"].consumable_cost(**self._data())

    def action_show(self):
        self._values()  # errors in the dialog
        return self.env.ref("athera_laundry.action_report_cost").report_action(self, data=self._data(), config=False)

    def action_xlsx(self):
        values = self._values()
        buffer = io.BytesIO()
        book = xlsxwriter.Workbook(buffer, {"in_memory": True})
        head = book.add_format({"bold": True, "bottom": 1})
        qty = book.add_format({"num_format": "#,##0.000"})
        money = book.add_format({"num_format": "#,##0"})
        bold = book.add_format({"num_format": "#,##0", "bold": True, "top": 1})
        sheet = book.add_worksheet("Biaya per kg")
        sheet.write(0, 0, values["title"], book.add_format({"bold": True, "font_size": 13}))
        sheet.write(1, 0, f"{values['company']} · {values['date_from']} s/d {values['date_to']}")
        sheet.write_row(3, 0, [_("Bahan"), _("Satuan"), _("Jumlah dipakai"), _("Biaya")], head)
        row = 3
        for line in values["rows"]:
            row += 1
            sheet.write_row(row, 0, [line["product"], line["uom"]])
            sheet.write_number(row, 2, line["qty"], qty)
            sheet.write_number(row, 3, line["cost"], money)
        row += 1
        sheet.write(row, 0, _("Total biaya bahan"))
        sheet.write_number(row, 3, values["total_cost"], bold)
        sheet.write(row + 1, 0, _("Kg diterima (%s order)", values["orders"]))
        sheet.write_number(row + 1, 3, values["kg"], book.add_format({"num_format": "#,##0.00"}))
        sheet.write(row + 2, 0, _("Biaya bahan per kg"))
        if values["cost_per_kg"] is None:
            sheet.write(row + 2, 3, "-")
        else:
            sheet.write_number(row + 2, 3, values["cost_per_kg"], bold)
        sheet.set_column(0, 0, 36)
        sheet.set_column(1, 3, 16)
        book.close()
        name = f"biaya_per_kg_{self.date_from}_{self.date_to}.xlsx"
        self.write({"file_data": BinaryBytes(buffer.getvalue()), "file_name": name})
        return {
            "type": "ir.actions.act_url",
            "target": "self",
            "url": f"/web/content/?model={self._name}&id={self.id}&field=file_data"
            f"&filename_field=file_name&download=true",
        }
