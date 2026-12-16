from odoo import fields, models


class ProductTemplate(models.Model):
    _inherit = "product.template"

    athera_laundry_item = fields.Boolean(
        string="Cucian (hitung kg/potong)",
        help="Baris order dengan produk ini dihitung sebagai cucian: satuan berat → kg, satuan lain → potong.",
    )
