import io

import xlsxwriter
from dateutil.relativedelta import relativedelta

from odoo import _, api, fields, models
from odoo.tools.binary import BinaryBytes


class AtheraL10nIdReportWizard(models.TransientModel):
    _name = "athera.l10n.id.report.wizard"
    _description = "Athera laba rugi / neraca"

    def _default_date_from(self):
        return self.env.company.compute_fiscalyear_dates(fields.Date.context_today(self))["date_from"]

    report = fields.Selection(
        [("profit_loss", "Laba Rugi"), ("balance_sheet", "Neraca")],
        string="Laporan",
        required=True,
        default="profit_loss",
    )
    date_from = fields.Date(string="Dari tanggal", default=_default_date_from)
    date_to = fields.Date(string="Sampai tanggal", required=True, default=fields.Date.context_today)
    compare = fields.Boolean(string="Bandingkan")
    compare_date_from = fields.Date(string="Pembanding dari")
    compare_date_to = fields.Date(string="Pembanding sampai")
    company_id = fields.Many2one(
        "res.company", string="Perusahaan", required=True, default=lambda self: self.env.company
    )
    xlsx_file = fields.Binary(readonly=True, attachment=False)
    xlsx_name = fields.Char(readonly=True)

    @api.onchange("compare", "date_from", "date_to")
    def _onchange_compare(self):
        """Default comparison: the same dates one year earlier."""
        if self.compare:
            if self.date_from:
                self.compare_date_from = self.date_from - relativedelta(years=1)
            if self.date_to:
                self.compare_date_to = self.date_to - relativedelta(years=1)

    def _data(self):
        self.ensure_one()
        data = {
            "report": self.report,
            "date_from": fields.Date.to_string(self.date_from),
            "date_to": fields.Date.to_string(self.date_to),
            "company_id": self.company_id.id,
        }
        if self.compare:
            data["compare_date_from"] = fields.Date.to_string(self.compare_date_from)
            data["compare_date_to"] = fields.Date.to_string(self.compare_date_to)
        return data

    def _statement(self):
        data = self._data()
        report = self.env["athera.l10n.id.report"]
        if self.report == "balance_sheet":
            return report.balance_sheet(data["date_to"], data["company_id"], data.get("compare_date_to"))
        return report.profit_loss(
            data["date_from"],
            data["date_to"],
            data["company_id"],
            data.get("compare_date_from"),
            data.get("compare_date_to"),
        )

    def action_show(self):
        self._statement()  # raise date/access errors in the dialog, not on the report page
        return self.env.ref("athera_l10n_id_reports.action_report_financial_statement").report_action(
            self,
            data=self._data(),
            config=False,  # no document layout used: skip its setup dialog
        )

    def action_xlsx(self):
        statement = self._statement()
        buffer = io.BytesIO()
        book = xlsxwriter.Workbook(buffer, {"in_memory": True})
        sheet = book.add_worksheet(statement["title"][:31])
        bold = book.add_format({"bold": True})
        money = book.add_format({"num_format": "#,##0.00"})
        money_bold = book.add_format({"num_format": "#,##0.00", "bold": True, "top": 1})
        sheet.write(0, 0, statement["title"], book.add_format({"bold": True, "font_size": 13}))
        sheet.write(1, 0, f"{statement['company']} · {statement['currency']} · {_('hanya entri berstatus Posted')}")
        heads = [_("Kode"), _("Keterangan")] + [col["label"] for col in statement["columns"]]
        sheet.write_row(3, 0, heads, book.add_format({"bold": True, "bottom": 1}))
        row = 4
        for line in statement["lines"]:
            if line["type"] == "section":
                row += 1
            sheet.write(row, 0, line["code"])
            sheet.write(
                row,
                1,
                ("    " if line["type"] == "account" else "") + line["label"],
                None if line["type"] == "account" else bold,
            )
            for col, amount in enumerate(line["amounts"], start=2):
                sheet.write_number(row, col, amount, money if line["type"] == "account" else money_bold)
            row += 1
        sheet.set_column(0, 0, 12)
        sheet.set_column(1, 1, 45)
        sheet.set_column(2, 1 + len(statement["columns"]), 20)
        sheet.freeze_panes(4, 2)
        book.close()
        prefix = "neraca" if self.report == "balance_sheet" else "laba_rugi"
        name = f"{prefix}_{statement['columns'][0]['date_to']}.xlsx"
        self.write({"xlsx_file": BinaryBytes(buffer.getvalue()), "xlsx_name": name})
        return {
            "type": "ir.actions.act_url",
            "target": "self",
            "url": f"/web/content/?model={self._name}&id={self.id}&field=xlsx_file"
            f"&filename_field=xlsx_name&download=true",
        }
