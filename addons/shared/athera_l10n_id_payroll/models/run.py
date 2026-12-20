import io

import xlsxwriter
from dateutil.relativedelta import relativedelta

from odoo import api, fields, models


class AtheraPayrollRun(models.Model):
    _inherit = "athera.payroll.run"

    athera_holiday_date = fields.Date(string="Holiday Date")
    athera_thr_late = fields.Boolean(string="Paid Late", compute="_compute_athera_thr_late")

    @api.depends("athera_holiday_date", "payment_date", "run_type")
    def _compute_athera_thr_late(self):
        Rate = self.env["athera.payroll.rate"]
        for rec in self:
            late = False
            if rec.run_type == "thr" and rec.athera_holiday_date and rec.payment_date:
                days = Rate._param("thr_days_before", rec.athera_holiday_date, default=7)
                late = rec.payment_date > rec.athera_holiday_date - relativedelta(days=int(days))
            rec.athera_thr_late = late

    @api.depends("date_from", "run_type", "athera_holiday_date")
    def _compute_name(self):
        super()._compute_name()
        for rec in self.filtered(lambda r: r.run_type == "thr" and r.athera_holiday_date):
            rec.name = self.env._("Holiday Allowance %s", rec.athera_holiday_date.strftime("%d/%m/%Y"))

    def action_export_withholding(self):
        """XLSX with the PPh 21 withholdings of the run (columns of the DJP bupot converter); marks them exported."""
        self._athera_check_manager()
        slips = self.slip_ids.filtered(lambda s: s.state in ("confirmed", "paid"))
        buffer = io.BytesIO()
        book = xlsxwriter.Workbook(buffer, {"in_memory": True})
        money = book.add_format({"num_format": "#,##0"})
        monthly = book.add_worksheet("BPMP")
        head = [
            "Masa Pajak",
            "Tahun Pajak",
            "NIK",
            "Nama",
            "Status PTKP",
            "Penghasilan Bruto",
            "Tarif TER (%)",
            "PPh 21 Dipotong",
            "PPh 21 DTP",
            "Perhitungan Tahunan",
        ]
        monthly.write_row(0, 0, head)
        yearly = book.add_worksheet("BPA1")
        yearly.write_row(
            0,
            0,
            [
                "Tahun Pajak",
                "NIK",
                "Nama",
                "Status PTKP",
                "Penghasilan Bruto Setahun",
                "Biaya Jabatan",
                "Iuran Pensiun / JHT / Zakat",
                "PTKP",
                "PKP",
                "PPh 21 Setahun",
                "PPh 21 Dipotong Sebelumnya",
                "PPh 21 Bulan Ini",
            ],
        )
        row = row_year = 1
        for slip in slips.sudo():
            nik = slip.employee_id.identification_id or ""
            pph = sum(slip.line_ids.filtered(lambda line: line.code == "PPH21").mapped("amount"))
            dtp = sum(slip.line_ids.filtered(lambda line: line.code == "DTP").mapped("amount"))
            monthly.write_row(
                row,
                0,
                [
                    slip.date_from.month,
                    slip.date_from.year,
                    nik,
                    slip.employee_id.name,
                    slip.athera_ptkp or "",
                    slip.athera_tax_gross,
                    slip.athera_ter_rate,
                    pph,
                    dtp,
                    "Ya" if slip.athera_tax_annual else "Tidak",
                ],
            )
            row += 1
            if slip.athera_tax_annual:
                yearly.write_row(
                    row_year,
                    0,
                    [
                        slip.date_from.year,
                        nik,
                        slip.employee_id.name,
                        slip.athera_ptkp or "",
                        slip.athera_year_gross,
                        slip.athera_year_biaya_jabatan,
                        slip.athera_year_deductible,
                        slip.athera_year_ptkp,
                        slip.athera_year_pkp,
                        slip.athera_year_tax,
                        slip.athera_year_withheld,
                        pph,
                    ],
                )
                row_year += 1
        monthly.set_column(2, 2, 20)
        monthly.set_column(5, 8, 16, money)
        yearly.set_column(4, 11, 16, money)
        book.close()
        slips.write({"athera_bupot_exported": True})
        attachment = self.env["ir.attachment"].create(
            {
                "name": f"pph21-{self.date_from.strftime('%Y-%m')}-{self.id}.xlsx",
                "raw": buffer.getvalue(),
                "res_model": self._name,
                "res_id": self.id,
            }
        )
        return {"type": "ir.actions.act_url", "url": f"/web/content/{attachment.id}?download=true", "target": "self"}
