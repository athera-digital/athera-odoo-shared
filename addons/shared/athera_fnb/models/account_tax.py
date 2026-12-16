from odoo import fields, models


class AccountTax(models.Model):
    _inherit = "account.tax"

    athera_is_pbjt = fields.Boolean(string="PBJT", help="Pajak daerah PBJT makanan/minuman (rekap PBJT).")
