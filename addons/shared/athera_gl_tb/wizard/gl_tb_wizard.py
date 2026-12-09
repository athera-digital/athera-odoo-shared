import io

import xlsxwriter

from odoo import _, fields, models
from odoo.tools.binary import BinaryBytes


class AtheraGlTbWizard(models.TransientModel):
    _name = "athera.gl.tb.wizard"
    _description = "Athera general ledger / trial balance export"

    def _default_date_from(self):
        return self.env.company.compute_fiscalyear_dates(fields.Date.context_today(self))["date_from"]

    date_from = fields.Date(required=True, default=_default_date_from)
    date_to = fields.Date(required=True, default=fields.Date.context_today)
    company_id = fields.Many2one("res.company", required=True, default=lambda self: self.env.company)
    xlsx_file = fields.Binary(readonly=True, attachment=False)
    xlsx_name = fields.Char(readonly=True)

    def _download(self, name, content):
        self.write({"xlsx_file": BinaryBytes(content), "xlsx_name": name})
        return {
            "type": "ir.actions.act_url",
            "target": "self",
            "url": f"/web/content/?model={self._name}&id={self.id}&field=xlsx_file"
            f"&filename_field=xlsx_name&download=true",
        }

    def _workbook(self, title, data):
        buffer = io.BytesIO()
        book = xlsxwriter.Workbook(buffer, {"in_memory": True})
        sheet = book.add_worksheet(title[:31])
        styles = {
            "title": book.add_format({"bold": True, "font_size": 13}),
            "head": book.add_format({"bold": True, "bottom": 1, "text_wrap": True}),
            "bold": book.add_format({"bold": True}),
            "money": book.add_format({"num_format": "#,##0.00"}),
            "money_bold": book.add_format({"num_format": "#,##0.00", "bold": True, "top": 1}),
        }
        sheet.write(0, 0, title, styles["title"])
        sheet.write(1, 0, f"{data['company']} · {data['date_from']} s/d {data['date_to']} · {data['currency']}")
        return buffer, book, sheet, styles

    def action_trial_balance_xlsx(self):
        self.ensure_one()
        data = self.env["athera.gl.tb.report"].trial_balance(self.date_from, self.date_to, self.company_id.id)
        buffer, book, sheet, styles = self._workbook(_("Neraca Saldo"), data)
        keys = ["opening_debit", "opening_credit", "debit", "credit", "closing_debit", "closing_credit"]
        heads = [
            _("Kode"),
            _("Akun"),
            _("Saldo Awal Debit"),
            _("Saldo Awal Kredit"),
            _("Mutasi Debit"),
            _("Mutasi Kredit"),
            _("Saldo Akhir Debit"),
            _("Saldo Akhir Kredit"),
        ]
        sheet.write_row(3, 0, heads, styles["head"])
        row = 4
        for line in data["rows"]:
            sheet.write(row, 0, line["code"])
            sheet.write(row, 1, line["name"])
            for col, key in enumerate(keys, start=2):
                sheet.write_number(row, col, line[key], styles["money"])
            row += 1
        sheet.write(row, 1, _("Total"), styles["bold"])
        for col, key in enumerate(keys, start=2):
            sheet.write_number(row, col, data["totals"][key], styles["money_bold"])
        sheet.set_column(0, 0, 12)
        sheet.set_column(1, 1, 40)
        sheet.set_column(2, 7, 18)
        sheet.freeze_panes(4, 2)
        book.close()
        return self._download(f"neraca_saldo_{data['date_from']}_{data['date_to']}.xlsx", buffer.getvalue())

    def action_general_ledger_xlsx(self):
        self.ensure_one()
        data = self.env["athera.gl.tb.report"].general_ledger(self.date_from, self.date_to, self.company_id.id)
        buffer, book, sheet, styles = self._workbook(_("Buku Besar"), data)
        heads = [
            _("Tanggal"),
            _("Entri"),
            _("Jurnal"),
            _("Partner"),
            _("Keterangan"),
            _("Debit"),
            _("Kredit"),
            _("Saldo"),
        ]
        sheet.write_row(3, 0, heads, styles["head"])
        row = 4
        for account in data["accounts"]:
            row += 1
            sheet.write(row, 0, f"{account['code']} {account['name']}", styles["bold"])
            row += 1
            sheet.write(row, 4, _("Saldo awal"))
            sheet.write_number(row, 7, account["opening_balance"], styles["money"])
            for line in account["lines"]:
                row += 1
                sheet.write_row(row, 0, [line["date"], line["move"], line["journal"], line["partner"], line["label"]])
                sheet.write_number(row, 5, line["debit"], styles["money"])
                sheet.write_number(row, 6, line["credit"], styles["money"])
                sheet.write_number(row, 7, line["balance"], styles["money"])
            row += 1
            sheet.write(row, 4, _("Saldo akhir"), styles["bold"])
            sheet.write_number(row, 5, account["debit"], styles["money_bold"])
            sheet.write_number(row, 6, account["credit"], styles["money_bold"])
            sheet.write_number(row, 7, account["closing_balance"], styles["money_bold"])
            row += 1
        sheet.set_column(0, 2, 12)
        sheet.set_column(3, 4, 30)
        sheet.set_column(5, 7, 18)
        sheet.freeze_panes(4, 0)
        book.close()
        return self._download(f"buku_besar_{data['date_from']}_{data['date_to']}.xlsx", buffer.getvalue())
