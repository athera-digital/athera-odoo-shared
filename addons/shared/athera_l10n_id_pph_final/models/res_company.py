from odoo import fields, models

TAXPAYER_TYPES = [
    ("individual", "Orang pribadi"),
    ("pt_perorangan", "Perseroan Perorangan"),
    ("cooperative", "Koperasi"),
    ("legacy", "Badan lama (sisa fasilitas PP 55/2022)"),
]


class ResCompany(models.Model):
    _inherit = "res.company"

    athera_pph_final_type = fields.Selection(TAXPAYER_TYPES, string="Jenis wajib pajak PPh Final")
    athera_pph_final_start_year = fields.Integer(string="Tahun mulai fasilitas")
    athera_pph_final_end_year = fields.Integer(
        string="Tahun terakhir fasilitas", help="Hanya untuk badan lama; koperasi = tahun mulai + 3."
    )
    athera_pph_final_journal_id = fields.Many2one(
        "account.journal", string="Jurnal PPh Final", domain="[('type', '=', 'general'), ('company_id', '=', id)]"
    )
    athera_pph_final_expense_account_id = fields.Many2one("account.account", string="Akun beban PPh Final")
    athera_pph_final_payable_account_id = fields.Many2one("account.account", string="Akun utang PPh Final")
