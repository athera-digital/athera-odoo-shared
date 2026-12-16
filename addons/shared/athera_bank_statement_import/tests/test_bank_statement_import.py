import io
from datetime import date

import openpyxl

from odoo.exceptions import AccessError, UserError
from odoo.tests import new_test_user, tagged
from odoo.tools.binary import BinaryBytes

from odoo.addons.account.tests.common import AccountTestInvoicingCommon

MT940 = """{1:F01BANKIDJAXXXX0000000000}{2:I940XXXXXXXXXXXXN}{4:
:20:STMT-0301
:25:0123456789
:28C:1/1
:60F:C260301%(cur)s1000000,00
:61:2603010301C250000,00NTRFINV-001//BANKREF1
:86:TRSF E-BANKING CR PT PELANGGAN SATU
INV-001
:61:2603020302D75000,50NCHGNONREF
:86:BIAYA ADM
:62F:C260302%(cur)s1174999,50
-}
{4:
:20:STMT-0303
:25:0123456789
:60F:C260302%(cur)s1174999,50
:61:260303C100000,00NTRFINV-002
:86:SETORAN TUNAI
:62F:C260303%(cur)s1274999,50
-}
"""

CSV_DEBIT_CREDIT = """Informasi Rekening - Mutasi Rekening
No. Rekening;0123456789
Periode;01/03/2026 - 03/03/2026

Tanggal;Keterangan;Debet;Kredit;Saldo
03/03/2026;TRSF KE PEMASOK;1,500.00;;9,000.00
02/03/2026;SETORAN;;500.00;10,500.00
01/03/2026;TRSF DARI PELANGGAN;;10,000.00;10,000.00

Saldo Akhir;;;;9,000.00
"""


@tagged("post_install", "-at_install")
class TestBankStatementImport(AccountTestInvoicingCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.journal = cls.company_data["default_journal_bank"]
        cls.currency = (cls.journal.currency_id or cls.journal.company_id.currency_id).name
        cls.importer = cls.env["athera.bank.statement.import"]

    def _mt940(self):
        return (MT940 % {"cur": self.currency}).encode()

    def _import(self, data, name="mutasi.txt", journal=None):
        return self.importer._import_file(journal or self.journal, data, name)

    def test_mt940_statements_lines_balances(self):
        lines = self._import(self._mt940(), "mt940.sta")
        statements = lines.statement_id.sorted("id")
        self.assertEqual(len(statements), 2)
        self.assertEqual(statements.mapped("name"), ["mt940.sta STMT-0301", "mt940.sta STMT-0303"])
        first = statements[0].line_ids.sorted("date")
        self.assertEqual(first.mapped("amount"), [250000.0, -75000.5])
        self.assertEqual(first.mapped("date"), [date(2026, 3, 1), date(2026, 3, 2)])
        self.assertEqual(first[0].payment_ref, "TRSF E-BANKING CR PT PELANGGAN SATU INV-001")
        self.assertEqual(first[0].ref, "INV-001")
        self.assertFalse(first[1].ref)  # NONREF
        self.assertEqual(statements[0].balance_start, 1000000.0)
        self.assertEqual(statements[0].balance_end_real, 1174999.5)
        self.assertEqual(statements[1].balance_end_real, 1274999.5)
        self.assertTrue(all(statements.mapped("is_complete")))
        log = self.importer.search([("journal_id", "=", self.journal.id)])
        self.assertEqual((log.line_count, log.skipped_count), (3, 0))

    def test_mt940_wrong_currency_or_account_refused(self):
        other = "EUR" if self.currency != "EUR" else "USD"
        with self.assertRaisesRegex(UserError, "Mata uang"):
            self._import((MT940 % {"cur": other}).encode())
        self.journal.bank_account_id = self.env["res.partner.bank"].create(
            {"account_number": "999-888-777", "partner_id": self.journal.company_id.partner_id.id}
        )
        with self.assertRaisesRegex(UserError, "bukan rekening jurnal"):
            self._import(self._mt940())
        self.journal.bank_account_id = self.env["res.partner.bank"].create(
            {"account_number": "0123-456-789", "partner_id": self.journal.company_id.partner_id.id}
        )
        self.assertEqual(len(self._import(self._mt940())), 3)

    def test_csv_debit_credit_header_block_newest_first(self):
        lines = self._import(CSV_DEBIT_CREDIT.encode(), "bca.csv").sorted("date")
        self.assertEqual(lines.mapped("amount"), [10000.0, 500.0, -1500.0])
        self.assertEqual(lines.mapped("payment_ref"), ["TRSF DARI PELANGGAN", "SETORAN", "TRSF KE PEMASOK"])
        statement = lines.statement_id
        self.assertEqual(len(statement), 1)
        self.assertEqual((statement.balance_start, statement.balance_end_real), (0.0, 9000.0))
        self.assertTrue(statement.is_complete)

    def test_xlsx_signed_amount_suffix_and_decimal_comma(self):
        self.journal.write(
            {
                "athera_csv_amount_col": "Mutasi",
                "athera_csv_ref_col": "No. Ref",
                "athera_csv_date_format": "yyyy-mm-dd",
                "athera_csv_decimal": ",",
            }
        )
        book = openpyxl.Workbook()
        sheet = book.active
        sheet.append(["Tanggal", "Keterangan", "No. Ref", "Mutasi", "Saldo"])
        sheet.append(["2026-03-01", "SETORAN", "R1", "1.000.000,00 CR", "1.000.000,00"])
        sheet.append([date(2026, 3, 2), "BIAYA", None, "2.500,00 DB", "997.500,00"])
        sheet.append(["2026-03-03", "TRANSFER", "R3", -7500, 990000])
        buffer = io.BytesIO()
        book.save(buffer)
        lines = self._import(buffer.getvalue(), "mandiri.xlsx").sorted("date")
        self.assertEqual(lines.mapped("amount"), [1000000.0, -2500.0, -7500.0])
        self.assertEqual(lines.mapped("ref"), ["R1", False, "R3"])
        self.assertEqual((lines.statement_id.balance_start, lines.statement_id.balance_end_real), (0.0, 990000.0))

    def test_duplicates(self):
        self._import(CSV_DEBIT_CREDIT.encode(), "a.csv")
        with self.assertRaisesRegex(UserError, "sudah pernah diimpor ke jurnal .* pada"):
            self._import(CSV_DEBIT_CREDIT.encode(), "a-copy.csv")
        # Same lines, different file (no footer): every line already there.
        with self.assertRaisesRegex(UserError, "Semua baris"):
            self._import(CSV_DEBIT_CREDIT.replace("Saldo Akhir;;;;9,000.00\n", "").encode(), "b.csv")
        # Overlapping download: one new line on 04/03.
        overlap = CSV_DEBIT_CREDIT.replace(
            "Tanggal;Keterangan;Debet;Kredit;Saldo\n",
            "Tanggal;Keterangan;Debet;Kredit;Saldo\n04/03/2026;BUNGA;;25.00;9,025.00\n",
        )
        lines = self._import(overlap.encode(), "c.csv")
        self.assertEqual((len(lines), lines.amount, lines.payment_ref), (1, 25.0, "BUNGA"))
        self.assertEqual((lines.statement_id.balance_start, lines.statement_id.balance_end_real), (9000.0, 9025.0))
        log = self.importer.search([("name", "=", "c.csv")])
        self.assertEqual((log.line_count, log.skipped_count), (1, 3))
        all_lines = self.env["account.bank.statement.line"].search([("journal_id", "=", self.journal.id)])
        self.assertEqual(len(all_lines), 4)

    def test_identical_lines_in_one_file_both_imported(self):
        data = "Tanggal;Keterangan;Debet;Kredit;Saldo\n01/03/2026;BIAYA;10.00;;\n01/03/2026;BIAYA;10.00;;\n"
        self.assertEqual(len(self._import(data.encode())), 2)

    def test_bad_rows(self):
        bad_date = "Tanggal;Keterangan;Debet;Kredit;Saldo\n01/03/2026;A;;5.00;\n32/13/2026;B;;7.00;\n"
        with self.assertRaisesRegex(UserError, "Baris 3: tanggal '32/13/2026'"):
            self._import(bad_date.encode())
        with self.assertRaisesRegex(UserError, "Kolom 'Saldo' tidak ditemukan"):
            self._import(b"Tanggal;Keterangan;Debet;Kredit\n01/03/2026;A;;5.00\n")
        with self.assertRaisesRegex(UserError, "Kolom 'Tanggal' tidak ditemukan"):
            self._import(b"Date;Description;Amount\n")
        with self.assertRaisesRegex(UserError, "Tidak ada baris"):
            self._import(b"Tanggal;Keterangan;Debet;Kredit;Saldo\n")

    def test_wizard_and_access(self):
        wizard = self.env["athera.bank.statement.import.wizard"].create(
            {"journal_id": self.journal.id, "data_file": BinaryBytes(self._mt940()), "filename": "w.sta"}
        )
        action = wizard.action_import()
        self.assertEqual(action["res_model"], "account.bank.statement.line")
        self.assertEqual(len(action["domain"][0][2]), 3)
        outsider = new_test_user(self.env, login="no_accounting", groups="base.group_user")
        with self.assertRaises(AccessError):
            self.env["athera.bank.statement.import.wizard"].with_user(outsider).create(
                {"journal_id": self.journal.id, "data_file": BinaryBytes(b"x"), "filename": "x.csv"}
            )

    def test_mail_hook(self):
        attachment = self.env["ir.attachment"].create({"name": "mail.sta", "raw": self._mt940()})
        result = self.journal._import_bank_statement(attachment)
        lines = self.env["account.bank.statement.line"].search(result["domain"])
        self.assertEqual(len(lines), 3)
