import io

import xlsxwriter

from odoo import api, fields, models
from odoo.tools.binary import BinaryBytes

REPORTS = [
    ("trial_balance", "Consolidated Trial Balance"),
    ("profit_loss", "Consolidated Profit and Loss"),
    ("balance_sheet", "Consolidated Balance Sheet"),
    ("intercompany", "Inter-company Reconciliation"),
]


class AtheraConsolidationReportWizard(models.TransientModel):
    _name = "athera.consolidation.report.wizard"
    _description = "Athera consolidation report"

    def _default_group(self):
        return self.env["athera.consolidation.group"].search([], limit=1)

    group_id = fields.Many2one("athera.consolidation.group", string="Group", required=True, default=_default_group)
    report = fields.Selection(REPORTS, required=True, default="profit_loss")
    date_from = fields.Date(string="From")
    date_to = fields.Date(string="To", required=True, default=fields.Date.context_today)
    xlsx_file = fields.Binary(readonly=True, attachment=False)
    xlsx_name = fields.Char(readonly=True)

    @api.onchange("group_id", "date_to")
    def _onchange_dates(self):
        if self.group_id and self.date_to and not self.date_from:
            self.date_from = self.group_id.company_id.compute_fiscalyear_dates(self.date_to)["date_from"]

    def _data(self):
        self.ensure_one()
        return {
            "report": self.report,
            "group_id": self.group_id.id,
            "date_from": fields.Date.to_string(self.date_from),
            "date_to": fields.Date.to_string(self.date_to),
        }

    @api.model
    def _statement_for(self, data):
        report = self.env["athera.consolidation.report"]
        if data["report"] == "balance_sheet":
            return report.balance_sheet(data["group_id"], data["date_to"])
        return getattr(report, data["report"])(data["group_id"], data["date_from"], data["date_to"])

    def _statement(self):
        return self._statement_for(self._data())

    def _report_action(self, xmlid):
        self._statement()  # raise date / access errors in the dialog, not on the report page
        return self.env.ref(xmlid).report_action(self, data=self._data(), config=False)

    def action_show(self):
        return self._report_action("athera_consolidation.action_report_consolidation")

    def action_pdf(self):
        return self._report_action("athera_consolidation.action_report_consolidation_pdf")

    def action_xlsx(self):
        statement = self._statement()
        buffer = io.BytesIO()
        book = xlsxwriter.Workbook(buffer, {"in_memory": True})
        sheet = book.add_worksheet(statement["title"][:31])
        bold = book.add_format({"bold": True})
        head = book.add_format({"bold": True, "bottom": 1})
        money = book.add_format({"num_format": "#,##0"})
        money_bold = book.add_format({"num_format": "#,##0", "bold": True, "top": 1})
        sheet.write(0, 0, statement["title"], book.add_format({"bold": True, "font_size": 13}))
        sheet.write(1, 0, f"{statement['group']} · {statement['currency']} · {self.env._('posted entries only')}")
        row = 3
        for warning in statement["warnings"]:
            sheet.write(row - 1, 0, warning)
            row += 1
        if self.report == "intercompany":
            heads = [
                self.env._("Company A"),
                self.env._("Company B"),
                self.env._("Side"),
                self.env._("A"),
                self.env._("B"),
                self.env._("Difference"),
            ]
            sheet.write_row(row, 0, heads, head)
            for line in statement["rows"]:
                row += 1
                sheet.write_row(row, 0, [line["company_a"], line["company_b"], line["side_label"]])
                for col, key in enumerate(("amount_a", "amount_b", "difference"), start=3):
                    sheet.write_number(row, col, line[key], money)
            sheet.set_column(0, 2, 30)
            sheet.set_column(3, 5, 18)
        else:
            labels = [col["label"] for col in statement["columns"]]
            sheet.write_row(row, 0, [self.env._("Code"), self.env._("Description"), *labels], head)
            if self.report == "trial_balance":
                lines = [
                    {"type": "account", "code": r["code"], "label": r["name"], "amounts": r["amounts"]}
                    for r in statement["rows"]
                ]
                lines.append(
                    {"type": "total", "code": "", "label": self.env._("Total"), "amounts": statement["totals"]}
                )
            else:
                lines = statement["lines"]
            for line in lines:
                row += 1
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
            sheet.set_column(0, 0, 12)
            sheet.set_column(1, 1, 45)
            sheet.set_column(2, 1 + len(labels), 18)
        book.close()
        name = f"{self.report}_{self.group_id.name}_{fields.Date.to_string(self.date_to)}.xlsx".replace(" ", "_")
        self.write({"xlsx_file": BinaryBytes(buffer.getvalue()), "xlsx_name": name})
        return {
            "type": "ir.actions.act_url",
            "target": "self",
            "url": f"/web/content/?model={self._name}&id={self.id}&field=xlsx_file"
            f"&filename_field=xlsx_name&download=true",
        }
