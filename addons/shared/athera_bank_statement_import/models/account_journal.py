from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

# selection key -> (label, strptime format); keys are plain because Odoo lowercases selection xmlids
DATE_FORMATS = {
    "dd/mm/yyyy": ("31/12/2026", "%d/%m/%Y"),
    "dd-mm-yyyy": ("31-12-2026", "%d-%m-%Y"),
    "yyyy-mm-dd": ("2026-12-31", "%Y-%m-%d"),
    "dd/mm/yy": ("31/12/26", "%d/%m/%y"),
}


class AccountJournal(models.Model):
    _inherit = "account.journal"

    athera_csv_date_col = fields.Char(string="Kolom tanggal", default="Tanggal")
    athera_csv_label_col = fields.Char(string="Kolom keterangan", default="Keterangan")
    athera_csv_amount_col = fields.Char(
        string="Kolom jumlah",
        help="Jumlah bertanda (+ masuk, - keluar); akhiran CR/K = masuk, DB/DR/D = keluar. "
        "Kosongkan untuk memakai kolom debet dan kredit.",
    )
    athera_csv_debit_col = fields.Char(string="Kolom debet (keluar)", default="Debet")
    athera_csv_credit_col = fields.Char(string="Kolom kredit (masuk)", default="Kredit")
    athera_csv_balance_col = fields.Char(string="Kolom saldo", default="Saldo")
    athera_csv_ref_col = fields.Char(string="Kolom referensi")
    athera_csv_date_format = fields.Selection(
        [(key, label) for key, (label, _fmt) in DATE_FORMATS.items()], string="Format tanggal", default="dd/mm/yyyy"
    )
    athera_csv_decimal = fields.Selection(
        [(".", "Titik (1,234.56)"), (",", "Koma (1.234,56)")], string="Pemisah desimal", default="."
    )

    @api.constrains("athera_csv_amount_col", "athera_csv_debit_col", "athera_csv_credit_col")
    def _check_athera_csv_amount(self):
        for journal in self.filtered(lambda j: j.type == "bank"):
            if not journal.athera_csv_amount_col and not (
                journal.athera_csv_debit_col and journal.athera_csv_credit_col
            ):
                raise ValidationError(_("Isi kolom jumlah, atau kolom debet dan kolom kredit."))

    def _import_bank_statement(self, attachments):
        """CE hook (mail to the journal alias): import each attachment, return the created lines."""
        self.ensure_one()
        importer = self.env["athera.bank.statement.import"]
        lines = self.env["account.bank.statement.line"]
        for attachment in attachments:
            lines |= importer._import_file(self, attachment.raw, attachment.name)
        return {"domain": [("id", "in", lines.ids)]}
