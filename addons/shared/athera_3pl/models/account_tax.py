from odoo import fields, models


class AccountTax(models.Model):
    _inherit = "account.tax"

    athera_is_ppn_bt = fields.Boolean(
        string="PPN Besaran Tertentu",
        help="PPN besaran tertentu jasa pengurusan transportasi (PMK 71/PMK.03/2022 Pasal 3 huruf c "
        "jo. PMK 11/2025): e-Faktur kode 05.",
    )
