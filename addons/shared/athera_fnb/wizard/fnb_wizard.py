import io

import xlsxwriter

from odoo import _, fields, models
from odoo.tools.binary import BinaryBytes


class AtheraFnbWizard(models.TransientModel):
    _name = "athera.fnb.wizard"
    _description = "Athera rekap PBJT dan food cost"

    def _default_date_from(self):
        return fields.Date.context_today(self).replace(day=1)

    year = fields.Integer(string="Tahun PBJT", required=True, default=lambda self: fields.Date.context_today(self).year)
    date_from = fields.Date(string="Food cost dari", required=True, default=_default_date_from)
    date_to = fields.Date(string="Food cost sampai", required=True, default=fields.Date.context_today)
    company_id = fields.Many2one(
        "res.company", string="Perusahaan", required=True, default=lambda self: self.env.company
    )
    xlsx_file = fields.Binary(readonly=True, attachment=False)
    xlsx_name = fields.Char(readonly=True)

    def _data(self):
        self.ensure_one()
        return {
            "year": self.year,
            "date_from": fields.Date.to_string(self.date_from),
            "date_to": fields.Date.to_string(self.date_to),
            "company_id": self.company_id.id,
        }

    def _values(self):
        data = self._data()
        report = self.env["athera.fnb.report"]
        return (
            report.pbjt_monthly(data["year"], data["company_id"]),
            report.food_cost(data["date_from"], data["date_to"], data["company_id"]),
        )

    def action_show(self):
        self._values()  # raise errors in the dialog, not on the report page
        return self.env.ref("athera_fnb.action_report_fnb").report_action(self, data=self._data(), config=False)

    def action_xlsx(self):
        pbjt, food = self._values()
        buffer = io.BytesIO()
        book = xlsxwriter.Workbook(buffer, {"in_memory": True})
        bold = book.add_format({"bold": True})
        head = book.add_format({"bold": True, "bottom": 1})
        money = book.add_format({"num_format": "#,##0.00"})
        money_bold = book.add_format({"num_format": "#,##0.00", "bold": True, "top": 1})
        sheet = book.add_worksheet("PBJT")
        sheet.write(0, 0, pbjt["title"], book.add_format({"bold": True, "font_size": 13}))
        sheet.write(1, 0, f"{pbjt['company']} · {pbjt['currency']} · {', '.join(pbjt['taxes'])}")
        sheet.write_row(3, 0, [_("Bulan"), _("Dasar pengenaan"), _("PBJT")], head)
        row = 3
        for line in pbjt["months"]:
            row += 1
            sheet.write(row, 0, line["label"])
            sheet.write_number(row, 1, line["base"], money)
            sheet.write_number(row, 2, line["tax"], money)
        row += 1
        sheet.write(row, 0, _("Total"), bold)
        sheet.write_number(row, 1, pbjt["totals"]["base"], money_bold)
        sheet.write_number(row, 2, pbjt["totals"]["tax"], money_bold)
        sheet.write(row + 2, 0, pbjt["note"])
        sheet.set_column(0, 0, 14)
        sheet.set_column(1, 2, 20)
        sheet = book.add_worksheet("Food cost")
        sheet.write(0, 0, food["title"], book.add_format({"bold": True, "font_size": 13}))
        sheet.write_row(2, 0, [_("Menu"), _("Harga jual"), _("Biaya resep"), _("Food cost %")], head)
        row = 2
        for item in food["items"]:
            row += 1
            sheet.write(row, 0, item["product"])
            sheet.write_number(row, 1, item["price"], money)
            sheet.write_number(row, 2, item["cost"], money)
            sheet.write_number(row, 3, item["food_cost_pct"])
        period = food["period"]
        row += 2
        sheet.write_row(row, 0, [_("Periode"), _("Penjualan"), _("HPP"), _("Food cost %")], head)
        sheet.write(row + 1, 0, _("Aktual"), bold)
        sheet.write_number(row + 1, 1, period["sales"], money_bold)
        sheet.write_number(row + 1, 2, period["cogs"], money_bold)
        sheet.write_number(row + 1, 3, period["food_cost_pct"], bold)
        sheet.set_column(0, 0, 32)
        sheet.set_column(1, 3, 18)
        book.close()
        self.write({"xlsx_file": BinaryBytes(buffer.getvalue()), "xlsx_name": f"fnb_{self.year}.xlsx"})
        return {
            "type": "ir.actions.act_url",
            "target": "self",
            "url": f"/web/content/?model={self._name}&id={self.id}&field=xlsx_file"
            f"&filename_field=xlsx_name&download=true",
        }
